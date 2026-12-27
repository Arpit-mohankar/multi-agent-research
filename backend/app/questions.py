"""What a user can do with questions. Everything that spends money starts here.

The start of anything new holds one database lock, so two requests at the same moment can't both use
the last place.
"""

from datetime import timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, func, select, text, update

from app.config import Settings
from app.jobs import Jobs
from app.site_limits import (
    Refusal,
    SiteUsage,
    cost_refusal,
    cost_today,
    questions_by_user,
    questions_last_hour,
    refusal,
)
from app.tables import ACTIVE, FollowUp, Question, Status, User, now
from app.types import Plan, Report

LOCK = 4711  # any number, as long as it's the only one


class NotAllowed(Exception):
    def __init__(self, code: str, message: str, http_status: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


REFUSALS = {
    Refusal.USER_LIMIT: "You have used all your questions.",
    Refusal.HOURLY_LIMIT: "The site is busy. Please try again in an hour.",
    Refusal.DAILY_COST: "The site has reached its spending limit for today. Try again tomorrow.",
}


def _not_found() -> NotAllowed:
    return NotAllowed("not_found", "There is no such question.", 404)


def _refuse(reason: Refusal | None) -> None:
    if reason:
        raise NotAllowed(reason, REFUSALS[reason], 429)


async def find(session: AsyncSession, user: User, question_id: UUID) -> Question:
    """Someone else's question looks like one that doesn't exist."""
    question = await session.get(Question, question_id, populate_existing=True)
    if question is None or question.user_id != user.id:
        raise _not_found()
    return question


async def find_shared(session: AsyncSession, question_id: UUID) -> Question:
    question = await session.get(Question, question_id)
    if question is None or not question.is_shared or question.status != Status.DONE:
        raise _not_found()
    return question


async def share(session: AsyncSession, user: User, question_id: UUID, shared: bool) -> None:
    async with session.begin():
        question = await find(session, user, question_id)
        if question.status != Status.DONE:
            raise NotAllowed("not_done", "You can share a report once it is finished.")
        question.is_shared = shared


async def examples(session: AsyncSession, settings: Settings) -> list[Question]:
    query = select(Question).where(
        col(Question.id).in_(settings.example_ids),
        col(Question.is_shared),
        col(Question.status) == Status.DONE,
    )
    found = {row.id: row for row in (await session.execute(query)).scalars()}
    return [found[example] for example in settings.example_ids if example in found]


async def expire_plans(session: AsyncSession, settings: Settings) -> None:
    oldest = now() - timedelta(hours=settings.site.hours_to_approve)
    await session.execute(
        update(Question)
        .where(col(Question.status) == Status.WAITING, col(Question.planned_at) < oldest)
        .values(status=Status.EXPIRED, finished_at=now())
    )


async def ask(
    session: AsyncSession,
    settings: Settings,
    jobs: Jobs,
    user: User,
    question_text: str,
    parent_id: UUID | None,
) -> Question:
    async with session.begin():
        await _lock(session)
        parent = await find(session, user, parent_id) if parent_id else None
        await _check_nothing_is_running(session, user)
        usage = SiteUsage(
            await questions_by_user(session, user.id),
            await questions_last_hour(session),
            await cost_today(session, _most(settings)),
        )
        _refuse(refusal(usage, settings.site, settings.run.max_cost_usd))
        question = Question(
            user_id=user.id, parent_id=parent_id, text=question_text, status=Status.PLANNING
        )
        session.add(question)
    jobs.plan(question, parent.text if parent else "")
    return question


async def approve(
    session: AsyncSession,
    settings: Settings,
    jobs: Jobs,
    user: User,
    question_id: UUID,
    edited: Plan | None,
) -> Question:
    """A second click finds the question already running and starts nothing."""
    async with session.begin():
        await _lock(session)
        await expire_plans(session, settings)
        question = await find(session, user, question_id)
        if question.status in (Status.RUNNING, Status.DONE):
            return question
        if question.status != Status.WAITING:
            raise NotAllowed(
                "not_waiting", f"This plan can't be approved: it is {question.status}."
            )
        await _check_nothing_is_running(session, user)
        today = await cost_today(session, _most(settings))
        _refuse(cost_refusal(today, settings.site, settings.run.max_cost_usd))
        plan = Plan(**question.plan)
        if edited:
            plan = plan.model_copy(
                update={"findings": edited.findings, "left_out": edited.left_out}
            )
        question.plan = plan.model_dump()
        question.status = Status.RUNNING
        question.started_at = now()
    jobs.research(question, plan)
    return question


async def cancel(session: AsyncSession, jobs: Jobs, user: User, question_id: UUID) -> None:
    async with session.begin():
        question = await find(session, user, question_id)
        await session.execute(
            update(Question)
            .where(col(Question.id) == question.id, col(Question.status) == Status.WAITING)
            .values(status=Status.CANCELLED, finished_at=now())
        )
        follow_ups = await follow_ups_of(session, question.id)
    for job_id in (question.id, *(follow_up.id for follow_up in follow_ups)):
        jobs.cancel(job_id)


async def ask_follow_up(
    session: AsyncSession,
    settings: Settings,
    jobs: Jobs,
    user: User,
    question_id: UUID,
    question_text: str,
) -> FollowUp:
    async with session.begin():
        await _lock(session)
        question = await find(session, user, question_id)
        if question.status != Status.DONE:
            raise NotAllowed("not_done", "You can ask about a report once it is finished.")
        await _check_nothing_is_running(session, user)
        earlier = await follow_ups_of(session, question.id)
        counted = [follow_up for follow_up in earlier if follow_up.status != Status.FAILED]
        if len(counted) >= settings.site.follow_ups_per_report:
            raise NotAllowed(
                "follow_up_limit", "You have asked all follow-ups for this report.", 429
            )
        today = await cost_today(session, _most(settings))
        _refuse(cost_refusal(today, settings.site, settings.follow_up.max_cost_usd))
        follow_up = FollowUp(question_id=question.id, text=question_text, status=Status.RUNNING)
        session.add(follow_up)
    jobs.follow_up(follow_up, Report(**question.report))
    return follow_up


async def follow_ups_of(session: AsyncSession, question_id: UUID) -> list[FollowUp]:
    query = select(FollowUp).where(col(FollowUp.question_id) == question_id)
    rows = await session.execute(query.order_by(col(FollowUp.created_at)))
    return list(rows.scalars())


def _most(settings: Settings) -> dict[type, object]:
    return {Question: settings.run.max_cost_usd, FollowUp: settings.follow_up.max_cost_usd}


async def _lock(session: AsyncSession) -> None:
    await session.execute(text("select pg_advisory_xact_lock(:lock)"), {"lock": LOCK})


async def _check_nothing_is_running(session: AsyncSession, user: User) -> None:
    questions = select(func.count()).where(
        col(Question.user_id) == user.id, col(Question.status).in_(ACTIVE)
    )
    follow_ups = (
        select(func.count())
        .select_from(FollowUp)
        .join(Question, col(Question.id) == col(FollowUp.question_id))
        .where(col(Question.user_id) == user.id, col(FollowUp.status).in_(ACTIVE))
    )
    for query in (questions, follow_ups):
        if (await session.execute(query)).scalar_one():
            raise NotAllowed("already_running", "Please wait until your last question is finished.")
