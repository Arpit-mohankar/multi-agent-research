"""The only way to call an AI model: inside the budget, with a fixed number of tries."""

import asyncio
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Protocol

from app.budget import LimitReached, RunBudget, Step, StopReason

SECONDS_BEFORE_RETRY = 1.0


class TemporaryFailure(Exception):
    """Slow or busy service, or a reply we can't use: worth another try.

    `cost_usd` is what the failed try cost. None means unknown, so the full estimate is charged.
    """

    def __init__(self, message: str = "", cost_usd: Decimal | None = None) -> None:
        super().__init__(message)
        self.cost_usd = cost_usd


class OutOfCredit(Exception):
    """The account has no money left: never worth another try."""


class Reply(Protocol):
    @property
    def cost_usd(self) -> Decimal: ...


async def ask[R: Reply](
    budget: RunBudget,
    step: Step,
    send: Callable[[], Awaitable[R]],
    max_cost_usd: Decimal,
    wait: float = SECONDS_BEFORE_RETRY,
) -> R | None:
    """None means every try failed, and the question continues without this part."""
    for attempt in range(1 + budget.limits.max_retries):
        try:
            async with budget.ai_call(step, max_cost_usd) as call:
                if attempt:
                    await asyncio.sleep(wait)
                try:
                    reply = await send()
                except TemporaryFailure as failure:
                    call.cost_usd = failure.cost_usd
                    raise
                call.cost_usd = reply.cost_usd
                return reply
        except TemporaryFailure:
            continue
        except OutOfCredit as error:
            budget.stop(StopReason.NO_AI_CREDIT)
            raise LimitReached(StopReason.NO_AI_CREDIT) from error
    return None
