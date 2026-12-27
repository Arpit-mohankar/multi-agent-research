"""The addresses the pages call. All of them start with /api."""

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select, text

from app import questions
from app.config import Settings
from app.jobs import Jobs
from app.login import GoogleAccount, NotSignedIn, check_google_token, save_user
from app.site_limits import questions_by_user
from app.tables import ACTIVE, Question, SavedStep, User
from app.types import Finding, LeftOutTopic, Plan, Report

router = APIRouter(prefix="/api")
dev_router = APIRouter(prefix="/api")  # only added when DEV_LOGIN is on

SECONDS_BETWEEN_LOOKS = 1.0
LOOKS_BETWEEN_SIGNS_OF_LIFE = 15  # so that no proxy closes a quiet connection


async def open_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessions() as session:
        yield session


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_jobs(request: Request) -> Jobs:
    return request.app.state.jobs


async def get_user(request: Request) -> User:
    user_id = request.session.get("user_id")
    async with request.app.state.sessions() as session:
        user = await session.get(User, user_id) if user_id else None
    if user is None:
        raise NotSignedIn("Please sign in.")
    return user


SessionUsed = Annotated[AsyncSession, Depends(open_session)]
SettingsUsed = Annotated[Settings, Depends(get_settings)]
JobsUsed = Annotated[Jobs, Depends(get_jobs)]
SignedIn = Annotated[User, Depends(get_user)]


def _text(shortest: int, longest: int) -> Any:
    return StringConstraints(strip_whitespace=True, min_length=shortest, max_length=longest)


type QuestionText = Annotated[str, _text(10, 500)]
type Statement = Annotated[str, _text(5, 600)]
type SearchWords = Annotated[str, _text(2, 380)]


class GoogleToken(BaseModel):
    credential: Annotated[str, _text(1, 5000)]


class NewQuestion(BaseModel):
    text: QuestionText
    parent_id: UUID | None = None


class NewFollowUp(BaseModel):
    text: Annotated[str, _text(3, 500)]


class EditedFinding(BaseModel):
    text: Statement
    search_for: SearchWords
    search_against: SearchWords


class EditedTopic(EditedFinding):
    topic: Statement


class EditedPlan(BaseModel):
    findings: Annotated[list[EditedFinding], Field(min_length=1)]
    left_out: Annotated[list[EditedTopic], Field(max_length=10)] = []


class Me(BaseModel):
    name: str
    email: str
    questions_left: int


class SiteInfo(BaseModel):
    google_client_id: str
    dev_login: bool
    contact_email: str
    tracing: bool  # the privacy page must name every service that sees a question
    questions_per_user: int
    examples: list["Example"]


class Example(BaseModel, from_attributes=True):
    id: UUID
    text: str


class Sharing(BaseModel):
    shared: bool


class Used(BaseModel):
    searches: int
    ai_calls: int
    seconds: float
    cost_usd: Decimal


class QuestionRow(BaseModel, from_attributes=True):
    id: UUID
    text: str
    status: str
    parent_id: UUID | None
    created_at: datetime


class FollowUpShown(BaseModel):
    id: UUID
    text: str
    status: str
    problem: str
    report: Report | None
    used: Used
    created_at: datetime


class QuestionShown(QuestionRow):
    problem: str
    plan: Plan | None
    report: Report | None
    used: Used
    follow_ups: list[FollowUpShown]
    follow_ups_left: int
    is_shared: bool


class SharedReport(BaseModel, from_attributes=True):
    """What anyone with the link sees: nothing about the user, and no follow-ups."""

    id: UUID
    text: str
    created_at: datetime
    report: Report


class StepShown(BaseModel, from_attributes=True):
    id: int
    follow_up_id: UUID | None
    seconds: float
    who: str
    text: str
    details: dict[str, Any]


@router.get("/health")
async def health(session: SessionUsed, settings: SettingsUsed) -> dict[str, str]:
    """Ready to work: the database answers. A deploy waits until it sees its own commit here."""
    await session.execute(text("select 1"))
    return {"status": "ok", "commit": settings.git_sha}


@router.get("/site")
async def site(session: SessionUsed, settings: SettingsUsed) -> SiteInfo:
    return SiteInfo(
        google_client_id=settings.google_client_id,
        dev_login=settings.dev_login,
        contact_email=settings.contact_email,
        tracing=settings.langsmith_tracing,
        questions_per_user=settings.site.questions_per_user,
        examples=[
            Example.model_validate(row) for row in await questions.examples(session, settings)
        ],
    )


@router.post("/login", status_code=204)
async def login(
    body: GoogleToken, request: Request, session: SessionUsed, settings: SettingsUsed
) -> None:
    account = await check_google_token(body.credential, settings.google_client_id)
    request.session["user_id"] = await save_user(session, account)


@dev_router.post("/dev-login", status_code=204)
async def dev_login(request: Request, session: SessionUsed) -> None:
    account = GoogleAccount("developer", "developer@localhost", "Developer")
    request.session["user_id"] = await save_user(session, account)


@router.post("/logout", status_code=204)
async def logout(request: Request) -> None:
    request.session.clear()


@router.get("/me")
async def me(user: SignedIn, session: SessionUsed, settings: SettingsUsed) -> Me:
    left = settings.site.questions_per_user - await questions_by_user(session, user.id)
    return Me(name=user.name, email=user.email, questions_left=max(left, 0))


@router.post("/questions", status_code=201)
async def ask(
    body: NewQuestion, user: SignedIn, session: SessionUsed, settings: SettingsUsed, jobs: JobsUsed
) -> QuestionRow:
    return await questions.ask(session, settings, jobs, user, body.text, body.parent_id)


@router.get("/questions")
async def history(
    user: SignedIn, session: SessionUsed, settings: SettingsUsed
) -> list[QuestionRow]:
    async with session.begin():
        await questions.expire_plans(session, settings)
        query = select(Question).where(col(Question.user_id) == user.id)
        rows = await session.execute(query.order_by(col(Question.created_at).desc()))
        return list(rows.scalars())


@router.get("/questions/{question_id}")
async def show(
    question_id: UUID, user: SignedIn, session: SessionUsed, settings: SettingsUsed
) -> QuestionShown:
    async with session.begin():
        await questions.expire_plans(session, settings)
        question = await questions.find(session, user, question_id)
        follow_ups = await questions.follow_ups_of(session, question_id)
    counted = [follow_up for follow_up in follow_ups if follow_up.status != "failed"]
    return QuestionShown(
        **question.model_dump(),
        used=Used(**question.model_dump()),
        follow_ups=[
            FollowUpShown(**row.model_dump(), used=Used(**row.model_dump())) for row in follow_ups
        ],
        follow_ups_left=max(settings.site.follow_ups_per_report - len(counted), 0),
    )


@router.post("/questions/{question_id}/approve")
async def approve(
    question_id: UUID,
    user: SignedIn,
    session: SessionUsed,
    settings: SettingsUsed,
    jobs: JobsUsed,
    body: EditedPlan | None = None,
) -> QuestionRow:
    edited = None
    if body:
        if len(body.findings) > settings.run.max_findings:
            most = settings.run.max_findings
            raise questions.NotAllowed("too_many_findings", f"At most {most} findings.", 422)
        edited = Plan(
            question="",
            kind="open",
            findings=[Finding(**finding.model_dump()) for finding in body.findings],
            left_out=[LeftOutTopic(**topic.model_dump()) for topic in body.left_out],
        )
    return await questions.approve(session, settings, jobs, user, question_id, edited)


@router.post("/questions/{question_id}/cancel", status_code=204)
async def cancel(question_id: UUID, user: SignedIn, session: SessionUsed, jobs: JobsUsed) -> None:
    await questions.cancel(session, jobs, user, question_id)


@router.post("/questions/{question_id}/follow-ups", status_code=201)
async def ask_follow_up(
    question_id: UUID,
    body: NewFollowUp,
    user: SignedIn,
    session: SessionUsed,
    settings: SettingsUsed,
    jobs: JobsUsed,
) -> dict[Literal["id"], UUID]:
    follow_up = await questions.ask_follow_up(session, settings, jobs, user, question_id, body.text)
    return {"id": follow_up.id}


@router.get("/questions/{question_id}/steps")
async def steps(question_id: UUID, user: SignedIn, session: SessionUsed) -> list[StepShown]:
    """The audit trail: how we got this answer."""
    await questions.find(session, user, question_id)
    return await _steps_after(session, question_id, 0)


@router.put("/questions/{question_id}/share", status_code=204)
async def share(question_id: UUID, body: Sharing, user: SignedIn, session: SessionUsed) -> None:
    await questions.share(session, user, question_id, body.shared)


@router.get("/shared/{question_id}")
async def shared(question_id: UUID, session: SessionUsed) -> SharedReport:
    return await questions.find_shared(session, question_id)


@router.get("/shared/{question_id}/steps")
async def shared_steps(question_id: UUID, session: SessionUsed) -> list[StepShown]:
    await questions.find_shared(session, question_id)
    return [
        step for step in await _steps_after(session, question_id, 0) if step.follow_up_id is None
    ]


async def _steps_after(session: AsyncSession, question_id: UUID, last: int) -> list[SavedStep]:
    query = select(SavedStep).where(
        col(SavedStep.question_id) == question_id, col(SavedStep.id) > last
    )
    return list((await session.execute(query.order_by(col(SavedStep.id)))).scalars())


async def own_question(question_id: UUID, user: SignedIn, request: Request) -> UUID:
    """With its own short session: live events would hold a database connection for minutes."""
    async with request.app.state.sessions() as session:
        return (await questions.find(session, user, question_id)).id


@router.get("/questions/{question_id}/events", response_class=EventSourceResponse)
async def events(
    question_id: Annotated[UUID, Depends(own_question)],
    request: Request,
    last_event_id: Annotated[int, Header(ge=0)] = 0,
) -> AsyncIterator[ServerSentEvent]:
    """Live progress: each step as it is saved, then "end" when nothing is running any more."""
    looks = 0
    while True:
        async with request.app.state.sessions() as session:
            # Read this before the steps: a job saves its last step before its result.
            question = await session.get(Question, question_id)
            jobs = [question, *await questions.follow_ups_of(session, question_id)]
            running = any(job.status in ACTIVE for job in jobs)
            new = await _steps_after(session, question_id, last_event_id)
        for step in new:
            last_event_id = step.id
            yield ServerSentEvent(
                event="step", id=str(step.id), data=StepShown.model_validate(step)
            )
        if not running:
            yield ServerSentEvent(event="end", data={"status": question.status})
            return
        looks += 1
        if looks % LOOKS_BETWEEN_SIGNS_OF_LIFE == 0:
            yield ServerSentEvent(comment="still working")
        await asyncio.sleep(SECONDS_BETWEEN_LOOKS)
