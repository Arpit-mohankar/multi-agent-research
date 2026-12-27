"""The budget of one question. Every search and AI call goes through it, so no agent can overspend.

Each step must leave enough for the steps after it, so a question that reaches a limit still ends
with a checked answer.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import NoReturn

from app.config import RunLimits


class Step(StrEnum):
    RESEARCH = "research"  # lead, research and second look
    JUDGE = "judge"
    WRITE = "write"
    CHECK = "check"  # does the evidence support each sentence?


STEPS_STILL_TO_COME = {Step.RESEARCH: 3, Step.JUDGE: 2, Step.WRITE: 1, Step.CHECK: 0}


class StopReason(StrEnum):
    SEARCHES = "searches"
    AI_CALLS = "ai_calls"
    TIME = "time"
    COST = "cost"
    NO_SEARCH_CREDIT = "no_search_credit"  # no more searching, but the later steps still run
    NO_AI_CREDIT = "no_ai_credit"  # nothing can run any more
    CANCELLED = "cancelled"  # by the user: nothing may run any more
    RESTART = "restart"  # the server is stopping: nothing may run any more


class LimitReached(Exception):
    def __init__(self, reason: StopReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


class TooManyFindings(ValueError):
    pass


@dataclass(frozen=True)
class Usage:
    """What a question has used. Saved while it waits for approval, so that wait costs no time."""

    searches: int = 0
    ai_calls: int = 0
    second_looks: int = 0
    seconds: float = 0
    cost_usd: Decimal = Decimal(0)


@dataclass
class AiCall:
    """Set `cost_usd` when the reply arrives. If it stays empty, the full estimate is charged."""

    cost_usd: Decimal | None = None


class RunBudget:
    def __init__(
        self,
        limits: RunLimits,
        used: Usage | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        used = used or Usage()
        self.limits = limits
        self.cut_short_by: StopReason | None = None  # the first limit reached, shown in the report
        self._searches = used.searches
        self._ai_calls = used.ai_calls
        self._second_looks = used.second_looks
        self._cost_usd = used.cost_usd
        self._clock = clock
        self._started = clock() - used.seconds
        self._stopped_by: StopReason | None = None
        self._search_credit_gone = False
        self._running: set[asyncio.Timeout] = set()

    @property
    def usage(self) -> Usage:
        return Usage(
            searches=self._searches,
            ai_calls=self._ai_calls,
            second_looks=self._second_looks,
            seconds=self._clock() - self._started,
            cost_usd=self._cost_usd,
        )

    @property
    def stopped(self) -> bool:
        """Cancelled or out of AI credit: not even the writer may run."""
        return self._stopped_by is not None

    def check_findings(self, count: int) -> None:
        """Call before showing a plan and again before running it: the user can edit it."""
        if count > self.limits.max_findings:
            raise TooManyFindings(f"{count} findings, but at most {self.limits.max_findings}")

    @asynccontextmanager
    async def search(self) -> AsyncIterator[None]:
        self._check_not_stopped()
        if self._search_credit_gone:
            self._refuse(StopReason.NO_SEARCH_CREDIT)
        if self._searches >= self.limits.max_searches:
            self._refuse(StopReason.SEARCHES)
        async with self._in_time(Step.RESEARCH):
            self._searches += 1
            yield

    @asynccontextmanager
    async def ai_call(self, step: Step, max_cost_usd: Decimal) -> AsyncIterator[AiCall]:
        """Charge the highest possible cost first, then correct it when the real cost is known.

        That way agents running at the same time can't all spend the same last cent.
        """
        self._check_not_stopped()
        if self._ai_calls_left(step) < 1:
            self._refuse(StopReason.AI_CALLS)
        if self._cost_left(step) < max_cost_usd:
            self._refuse(StopReason.COST)
        call = AiCall()
        async with self._in_time(step):
            self._ai_calls += 1
            self._cost_usd += max_cost_usd
            try:
                yield call
            finally:
                if call.cost_usd is not None:
                    self._cost_usd += call.cost_usd - max_cost_usd

    def start_second_look(self) -> bool:
        """True if the first verdicts may be tested with one more search each. Counts it."""
        if self._stopped_by or self.cut_short_by:
            return False
        if self._second_looks >= self.limits.max_second_looks:
            return False
        short_of = self._short_of()
        if short_of:
            self.cut_short_by = short_of
            return False
        self._second_looks += 1
        return True

    def search_credit_gone(self) -> None:
        self._search_credit_gone = True
        self._note(StopReason.NO_SEARCH_CREDIT)

    def stop(self, reason: StopReason) -> None:
        """End the whole question now, including calls that are waiting for a reply."""
        self._stopped_by = self._stopped_by or reason
        self._note(reason)
        for timeout in self._running:
            if not timeout.expired():
                timeout.reschedule(asyncio.get_running_loop().time())

    def _ai_calls_left(self, step: Step) -> int:
        kept = STEPS_STILL_TO_COME[step] * self.limits.reserved_ai_calls
        return self.limits.max_ai_calls - self._ai_calls - kept

    def _cost_left(self, step: Step) -> Decimal:
        kept = STEPS_STILL_TO_COME[step] * self.limits.reserved_cost_usd
        return self.limits.max_cost_usd - self._cost_usd - kept

    def _seconds_left(self, step: Step) -> float:
        kept = STEPS_STILL_TO_COME[step] * self.limits.reserved_seconds
        return self.limits.max_seconds - (self._clock() - self._started) - kept

    def _short_of(self) -> StopReason | None:
        if self._searches >= self.limits.max_searches:
            return StopReason.SEARCHES
        if self._ai_calls_left(Step.RESEARCH) < 1:
            return StopReason.AI_CALLS
        if self._cost_left(Step.RESEARCH) <= 0:
            return StopReason.COST
        if self._seconds_left(Step.RESEARCH) <= 0:
            return StopReason.TIME
        return None

    def _check_not_stopped(self) -> None:
        if self._stopped_by:
            raise LimitReached(self._stopped_by)

    def _note(self, reason: StopReason) -> None:
        self.cut_short_by = self.cut_short_by or reason

    def _refuse(self, reason: StopReason) -> NoReturn:
        self._note(reason)
        raise LimitReached(reason)

    @asynccontextmanager
    async def _in_time(self, step: Step) -> AsyncIterator[None]:
        seconds = self._seconds_left(step)
        if seconds <= 0:
            self._refuse(StopReason.TIME)
        timeout = asyncio.timeout(seconds)
        try:
            async with timeout:
                self._running.add(timeout)
                yield
        except TimeoutError:
            if not timeout.expired():
                raise  # the service's own timeout, not our limit
            self._refuse(self._stopped_by or StopReason.TIME)
        finally:
            self._running.discard(timeout)
