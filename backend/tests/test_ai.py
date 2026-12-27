from dataclasses import dataclass
from decimal import Decimal

import pytest

from app.ai import OutOfCredit, TemporaryFailure, ask
from app.budget import LimitReached, RunBudget, Step, StopReason
from app.config import RunLimits

PRICE = Decimal("0.001")


@dataclass
class FakeReply:
    cost_usd: Decimal = PRICE


class FakeModel:
    """Fails with each given error in turn, then answers."""

    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.calls = 0

    async def __call__(self) -> FakeReply:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return FakeReply()


@pytest.fixture
def budget() -> RunBudget:
    return RunBudget(RunLimits())


async def test_answer(budget):
    model = FakeModel()
    assert await ask(budget, Step.RESEARCH, model, PRICE, wait=0) == FakeReply()
    assert budget.usage.ai_calls == 1


async def test_two_retries_can_save_it(budget):
    model = FakeModel(TemporaryFailure(), TemporaryFailure())
    assert await ask(budget, Step.RESEARCH, model, PRICE, wait=0) == FakeReply()
    assert budget.usage.ai_calls == 3


async def test_gives_up_after_two_retries_without_ending_the_question(budget):
    model = FakeModel(*[TemporaryFailure()] * 10)
    assert await ask(budget, Step.RESEARCH, model, PRICE, wait=0) is None
    assert model.calls == 3
    assert budget.cut_short_by is None


async def test_retries_cannot_pass_the_call_limit(budget):
    model = FakeModel(*[TemporaryFailure()] * 100)
    with pytest.raises(LimitReached):
        for _ in range(20):
            await ask(budget, Step.RESEARCH, model, Decimal(0), wait=0)
    assert model.calls == 16


async def test_out_of_credit_stops_everything_without_a_retry(budget):
    model = FakeModel(OutOfCredit())
    for step in (Step.RESEARCH, Step.JUDGE, Step.WRITE):
        with pytest.raises(LimitReached) as stop:
            await ask(budget, step, model, PRICE, wait=0)
        assert stop.value.reason == StopReason.NO_AI_CREDIT
    assert model.calls == 1


async def test_other_errors_are_not_hidden_or_retried(budget):
    model = FakeModel(KeyError("bug"))
    with pytest.raises(KeyError):
        await ask(budget, Step.RESEARCH, model, PRICE, wait=0)
    assert model.calls == 1
