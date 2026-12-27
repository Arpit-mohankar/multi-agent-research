"""Each limit of one question really stops it, and the later steps can still finish."""

import asyncio
from decimal import Decimal

import pytest

from app.budget import LimitReached, RunBudget, Step, StopReason, TooManyFindings, Usage
from app.config import RunLimits

CENT = Decimal("0.01")
SMALL = Decimal("0.0001")
SECONDS = [(Step.RESEARCH, 120), (Step.JUDGE, 140), (Step.WRITE, 160), (Step.CHECK, 180)]


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def budget(clock: Clock) -> RunBudget:
    return RunBudget(RunLimits(), clock=clock)


async def call(budget: RunBudget, step: Step, cost: Decimal = SMALL) -> None:
    async with budget.ai_call(step, cost) as ai_call:
        ai_call.cost_usd = cost


async def calls_until_refused(budget: RunBudget, step: Step, cost: Decimal = SMALL) -> int:
    for done in range(1000):
        try:
            await call(budget, step, cost)
        except LimitReached:
            return done
    raise AssertionError("never stopped")


def test_findings(budget):
    budget.check_findings(3)
    with pytest.raises(TooManyFindings):
        budget.check_findings(4)


async def test_searches(budget):
    for _ in range(10):
        async with budget.search():
            pass
    with pytest.raises(LimitReached) as stop:
        async with budget.search():
            pytest.fail("the 11th search ran")
    assert stop.value.reason == StopReason.SEARCHES
    assert budget.cut_short_by == StopReason.SEARCHES
    assert budget.usage.searches == 10


async def test_failed_searches_count_too(budget):
    for _ in range(10):
        with pytest.raises(OSError):
            async with budget.search():
                raise OSError
    with pytest.raises(LimitReached):
        async with budget.search():
            pass


async def test_ai_calls_leave_enough_for_the_later_steps(budget):
    assert await calls_until_refused(budget, Step.RESEARCH) == 16
    assert await calls_until_refused(budget, Step.JUDGE) == 3
    assert await calls_until_refused(budget, Step.WRITE) == 3
    assert await calls_until_refused(budget, Step.CHECK) == 3
    assert budget.usage.ai_calls == 25
    assert budget.cut_short_by == StopReason.AI_CALLS


async def test_cost_leaves_enough_for_the_later_steps(budget):
    assert await calls_until_refused(budget, Step.RESEARCH, CENT) == 2
    assert await calls_until_refused(budget, Step.JUDGE, CENT) == 1
    assert await calls_until_refused(budget, Step.WRITE, CENT) == 1
    assert await calls_until_refused(budget, Step.CHECK, CENT) == 1
    assert budget.usage.cost_usd == Decimal("0.05")
    assert budget.cut_short_by == StopReason.COST


async def test_agents_at_the_same_time_cannot_overspend_together(budget):
    async def agent() -> bool:
        try:
            async with budget.ai_call(Step.RESEARCH, CENT) as ai_call:
                await asyncio.sleep(0.01)
                ai_call.cost_usd = CENT
        except LimitReached:
            return False
        return True

    assert sum(await asyncio.gather(*(agent() for _ in range(10)))) == 2
    assert budget.usage.cost_usd == Decimal("0.02")


async def test_real_cost_replaces_the_estimate(budget):
    async with budget.ai_call(Step.RESEARCH, CENT) as ai_call:
        assert budget.usage.cost_usd == CENT
        ai_call.cost_usd = SMALL
    assert budget.usage.cost_usd == SMALL


async def test_unknown_cost_is_charged_in_full(budget):
    with pytest.raises(OSError):
        async with budget.ai_call(Step.RESEARCH, CENT):
            raise OSError
    assert budget.usage.cost_usd == CENT


async def test_time_leaves_enough_for_the_later_steps(budget, clock):
    for step, seconds in SECONDS:
        clock.now = 1000 + seconds - 1
        await call(budget, step)
        clock.now = 1000 + seconds
        with pytest.raises(LimitReached) as stop:
            await call(budget, step)
        assert stop.value.reason == StopReason.TIME


@pytest.mark.parametrize("kind", ["search", "ai_call"])
async def test_time_cuts_off_a_call_that_hangs(kind):
    budget = RunBudget(RunLimits(max_seconds=0.05, reserved_seconds=0))
    hanging = budget.search() if kind == "search" else budget.ai_call(Step.RESEARCH, SMALL)
    with pytest.raises(LimitReached) as stop:
        async with asyncio.timeout(5), hanging:
            await asyncio.sleep(60)
    assert stop.value.reason == StopReason.TIME
    assert budget.cut_short_by == StopReason.TIME


async def test_a_timeout_of_the_service_is_not_our_limit(budget):
    with pytest.raises(TimeoutError):
        async with budget.search():
            raise TimeoutError
    assert budget.cut_short_by is None


async def test_only_one_extra_round(budget):
    assert budget.start_extra_round()
    assert not budget.start_extra_round()
    assert budget.usage.extra_rounds == 1
    assert budget.cut_short_by is None


@pytest.mark.parametrize(
    ("used", "reason"),
    [
        (Usage(searches=10), StopReason.SEARCHES),
        (Usage(ai_calls=16), StopReason.AI_CALLS),
        (Usage(cost_usd=Decimal("0.029")), StopReason.COST),
        (Usage(seconds=120), StopReason.TIME),
    ],
)
async def test_no_extra_round_without_budget_for_it(clock, used, reason):
    budget = RunBudget(RunLimits(), used, clock)
    assert not budget.start_extra_round()
    assert budget.cut_short_by == reason
    await call(budget, Step.JUDGE)
    await call(budget, Step.WRITE)
    await call(budget, Step.CHECK)


async def test_waiting_for_approval_costs_no_time_but_keeps_the_count(budget, clock):
    async with budget.search():
        clock.now += 5
    await call(budget, Step.RESEARCH)
    saved = budget.usage
    clock.now += 23 * 3600

    continued = RunBudget(RunLimits(), saved, clock)
    assert continued.usage == Usage(searches=1, ai_calls=1, seconds=5, cost_usd=SMALL)
    await call(continued, Step.RESEARCH)


async def test_cancel_ends_waiting_calls_at_once_and_blocks_new_ones(budget):
    async def agent() -> None:
        async with budget.ai_call(Step.RESEARCH, SMALL):
            await asyncio.sleep(60)

    agents = [asyncio.create_task(agent()) for _ in range(3)]
    await asyncio.sleep(0.01)
    budget.stop(StopReason.CANCELLED)
    budget.stop(StopReason.CANCELLED)  # a second click changes nothing
    async with asyncio.timeout(1):
        results = await asyncio.gather(*agents, return_exceptions=True)
    assert [error.reason for error in results] == [StopReason.CANCELLED] * 3

    for step in Step:
        with pytest.raises(LimitReached):
            await call(budget, step)
    with pytest.raises(LimitReached):
        async with budget.search():
            pass
    assert not budget.start_extra_round()
    assert budget.usage.ai_calls == 3


async def test_without_search_credit_the_later_steps_still_run(budget):
    budget.search_credit_gone()
    with pytest.raises(LimitReached) as stop:
        async with budget.search():
            pass
    assert stop.value.reason == StopReason.NO_SEARCH_CREDIT
    assert not budget.start_extra_round()
    await call(budget, Step.JUDGE)
    await call(budget, Step.WRITE)
    await call(budget, Step.CHECK)
    assert budget.cut_short_by == StopReason.NO_SEARCH_CREDIT
