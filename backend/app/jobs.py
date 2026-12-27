"""Runs questions and follow-ups in the background and saves every step and result.

They live in this process, so the API must run as one process. If it stops, what was running is
marked as failed at the next start and never continues by itself.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from langsmith import traceable
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlmodel import col, update

from app.agents import CannotResearch, ModelClient, Run, ServiceDown, make_plan
from app.budget import LimitReached, RunBudget, StopReason, Usage
from app.config import RunLimits, Settings
from app.follow_up import answer_follow_up
from app.graph import research
from app.search import SearchEngine
from app.steps import AuditStep, AuditTrail
from app.tables import ACTIVE, FollowUp, Question, SavedStep, Status, now
from app.types import Plan, Report

log = logging.getLogger(__name__)

RESTARTED = "The server was restarted while this was running. It doesn't count as a question."
OUR_FAULT = "Something went wrong on our side. It doesn't count as a question."
STOPPED = {
    StopReason.NO_AI_CREDIT: "The site has no AI credit left at the moment.",
    StopReason.NO_SEARCH_CREDIT: "The site has used all its web searches for this month.",
    StopReason.RESTART: RESTARTED,
}
SECONDS_TO_STOP = 5
SECONDS_BEFORE_SAVING_AGAIN = (0, 2, 10)

type Work = Callable[[Run], Awaitable[dict[str, Any]]]


def _traced(name: str, agent):
    # The run holds settings and connections, which don't belong in a trace.
    return traceable(name=name, process_inputs=lambda inputs: {**inputs, "run": None})(agent)


def used_so_far(row: Question) -> Usage:
    return Usage(row.searches, row.ai_calls, row.second_looks, row.seconds, row.cost_usd)


class Jobs:
    def __init__(
        self,
        settings: Settings,
        sessions: async_sessionmaker[AsyncSession],
        models: ModelClient,
        engine: SearchEngine,
        retry_wait: float = 1.0,
    ) -> None:
        self._settings = settings
        self._sessions = sessions
        self._models = models
        self._engine = engine
        self._retry_wait = retry_wait
        self._budgets: dict[UUID, RunBudget] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    def plan(self, question: Question, earlier: str) -> None:
        async def work(run: Run) -> dict[str, Any]:
            plan = await _traced("Plan", make_plan)(run, question.text, earlier)
            return {"status": Status.WAITING, "plan": plan.model_dump(), "planned_at": now()}

        self._start(question, question.id, self._settings.run, work)

    def research(self, question: Question, plan: Plan) -> None:
        async def work(run: Run) -> dict[str, Any]:
            report = await research(run, plan)
            return {"status": Status.DONE, "report": report.model_dump(mode="json")}

        self._start(question, question.id, self._settings.run, work)

    def follow_up(self, follow_up: FollowUp, report: Report) -> None:
        async def work(run: Run) -> dict[str, Any]:
            answer = await _traced("Follow-up", answer_follow_up)(run, report, follow_up.text)
            return {"status": Status.DONE, "report": answer.model_dump(mode="json")}

        self._start(follow_up, follow_up.question_id, self._settings.follow_up, work)

    def cancel(self, job_id: UUID) -> None:
        if budget := self._budgets.get(job_id):
            budget.stop(StopReason.CANCELLED)

    async def stop_all(self) -> None:
        for budget in self._budgets.values():
            budget.stop(StopReason.RESTART)
        if self._tasks:
            await asyncio.wait(self._tasks, timeout=SECONDS_TO_STOP)

    async def fail_what_was_running(self) -> None:
        """At the start nothing can be running yet, so these were cut off."""
        async with self._sessions.begin() as session:
            for table in (Question, FollowUp):
                await session.execute(
                    update(table)
                    .where(col(table.status).in_(ACTIVE))
                    .values(status=Status.FAILED, problem=RESTARTED, finished_at=now())
                )

    def _start(
        self, row: Question | FollowUp, question_id: UUID, limits: RunLimits, work: Work
    ) -> None:
        budget = RunBudget(limits, used_so_far(row))
        self._budgets[row.id] = budget
        task = asyncio.create_task(self._work(type(row), row.id, question_id, budget, work))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _work(
        self,
        table: type[Question] | type[FollowUp],
        row_id: UUID,
        question_id: UUID,
        budget: RunBudget,
        work: Work,
    ) -> None:
        steps: asyncio.Queue[AuditStep | None] = asyncio.Queue()

        async def save_steps() -> None:
            while step := await steps.get():
                async with self._sessions.begin() as session:
                    session.add(
                        SavedStep(
                            question_id=question_id,
                            follow_up_id=row_id if table is FollowUp else None,
                            **step.model_dump(mode="json"),
                        )
                    )
                    # Saved with each step, so a crash can't hide what was spent.
                    await _change(session, table, row_id, vars(budget.usage))

        run = Run(
            self._settings,
            budget,
            self._models,
            self._engine,
            AuditTrail(steps.put_nowait, budget.usage.seconds),
            retry_wait=self._retry_wait,
        )
        try:
            async with asyncio.TaskGroup() as group:
                group.create_task(save_steps())
                result = await _outcome(run, work)
                steps.put_nowait(None)
        except* Exception:
            log.exception("The steps of %s could not be saved", row_id)
            result = {"status": Status.FAILED, "problem": OUR_FAULT}
        if result["status"] != Status.WAITING:
            result["finished_at"] = now()
        for wait in SECONDS_BEFORE_SAVING_AGAIN:
            await asyncio.sleep(wait)
            try:
                async with self._sessions.begin() as session:
                    await _change(session, table, row_id, {**vars(budget.usage), **result})
                break
            except Exception:
                log.exception("The result of %s could not be saved", row_id)
        del self._budgets[row_id]
        used = budget.usage
        log.info(
            "Finished",
            extra={
                "job": table.__name__,
                "id": row_id,
                "status": result["status"],
                "seconds": round(used.seconds, 1),
                "searches": used.searches,
                "ai_calls": used.ai_calls,
                "cost_usd": used.cost_usd,
            },
        )


async def _outcome(run: Run, work: Work) -> dict[str, Any]:
    try:
        return await work(run)
    except CannotResearch as problem:
        return {"status": Status.REFUSED, "problem": str(problem)}
    except ServiceDown as problem:
        return {"status": Status.FAILED, "problem": str(problem)}
    except LimitReached as limit:
        if limit.reason == StopReason.CANCELLED:
            return {"status": Status.CANCELLED}
        problem = STOPPED.get(limit.reason, OUR_FAULT)
        return {"status": Status.FAILED, "problem": problem}
    except Exception:
        log.exception("A job failed")
        return {"status": Status.FAILED, "problem": OUR_FAULT}


async def _change(session: AsyncSession, table, row_id: UUID, values: dict[str, Any]) -> None:
    await session.execute(update(table).where(col(table.id) == row_id).values(**values))
