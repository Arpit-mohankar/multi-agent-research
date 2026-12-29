import json

import pytest

from app import prompts
from app.ai import TemporaryFailure
from evals.make_claims import to_label
from evals.second_look import load
from evals.skeptic import (
    LIMITS,
    NO_SKEPTIC,
    SKEPTIC,
    STRICT_RULE,
    STRICTER,
    Result,
    decide,
    passes,
    three_ways,
)
from tests.fakes import FakeModels, judge_answer, make_run, plan, verdict


def result(true, none, skeptic, stricter=None, text="A") -> Result:
    ways = {NO_SKEPTIC: none, SKEPTIC: skeptic, STRICTER: stricter or none}
    return Result(text, true, none, ways)


def false_ones(count: int, skeptic: str, stricter: str = "holds_up") -> list[Result]:
    """False statements that get through without a skeptic, two different ones in turn."""
    return [result(False, "holds_up", skeptic, stricter, f"F{n % 2}") for n in range(count)]


def test_statements_are_complete_and_half_are_false():
    cases = load("tempting")
    truth = [value for _, values in cases for value in values]
    assert (truth.count(False), truth.count(True)) == (12, 12)
    assert all(len(plan.findings) == 3 for plan, _ in cases)


def test_a_skeptic_must_catch_three_more_from_two_different_statements():
    assert passes(false_ones(3, "mixed"), SKEPTIC)
    assert not passes(false_ones(2, "mixed"), SKEPTIC)
    same = [result(False, "holds_up", "mixed", text="F") for _ in range(4)]
    assert not passes(same, SKEPTIC)


def test_a_skeptic_may_lose_one_true_statement_and_reject_none():
    caught = false_ones(3, "does_not_hold_up")
    lost = result(True, "holds_up", "mixed")
    assert passes([*caught, lost], SKEPTIC)
    assert not passes([*caught, lost, lost], SKEPTIC)
    assert not passes([*caught, result(True, "holds_up", "does_not_hold_up")], SKEPTIC)


def test_unclear_statements_are_not_counted():
    assert not passes([result(None, "holds_up", "mixed", text=f"U{n}") for n in range(5)], SKEPTIC)


def test_the_decision():
    assert decide(false_ones(2, "mixed", "mixed")) == NO_SKEPTIC
    assert decide(false_ones(3, "mixed")) == SKEPTIC
    assert decide(false_ones(3, "holds_up", "mixed")) == STRICTER
    assert decide(false_ones(4, "mixed", "mixed")) == STRICTER  # equal: the one with the rule
    better = [*false_ones(4, "mixed", "mixed"), result(False, "holds_up", "mixed", "holds_up")]
    assert decide(better) == SKEPTIC


async def test_three_ways_start_from_the_same_verdicts():
    answers = [
        judge_answer(verdict(1, "holds_up"), verdict(2, "not_enough_evidence", "a missing figure")),
        judge_answer(verdict(1, "holds_up"), verdict(2, "holds_up")),
        judge_answer(verdict(1, "mixed"), verdict(2, "holds_up")),
        judge_answer(verdict(1, "does_not_hold_up"), verdict(2, "holds_up")),
    ]
    models = FakeModels(JudgeAnswer=answers)
    run = make_run(models, LIMITS)
    first, ways = await three_ways(run, plan())

    assert first.verdicts[0].verdict == "holds_up"
    assert {way: judged.verdicts[0].verdict for way, judged in ways.items()} == {
        NO_SKEPTIC: "holds_up",
        SKEPTIC: "mixed",
        STRICTER: "does_not_hold_up",
    }
    # Two for the first round, one extra search for all, one skeptic each for the last two ways.
    readers = [request.instructions for request in models.asked(prompts.ReaderAnswer)]
    assert readers.count(prompts.EXTRA) == 1
    assert readers.count(prompts.SKEPTIC) == 1
    assert readers.count(prompts.SKEPTIC + STRICT_RULE) == 1
    judges = models.asked(prompts.JudgeAnswer)
    assert [STRICT_RULE in request.instructions for request in judges] == [False] * 3 + [True]
    assert "against A" not in judges[1].text and "Skeptic's concern" not in judges[1].text
    assert "Skeptic's concern" in judges[2].text and "Skeptic's concern" in judges[3].text
    # The skeptics read the same pages, paid for once.
    assert run.engine.queries.count("against A") == 1


async def test_without_an_accepted_statement_there_is_nothing_for_a_skeptic():
    models = FakeModels(JudgeAnswer=judge_answer(verdict(1, "mixed"), verdict(2, "mixed")))
    first, ways = await three_ways(make_run(models, LIMITS), plan())
    assert all(judged is first for judged in ways.values())
    assert len(models.asked(prompts.JudgeAnswer)) == 1


async def test_a_failed_judge_gives_no_verdicts():
    models = FakeModels(JudgeAnswer=TemporaryFailure("down"))
    first, ways = await three_ways(make_run(models, LIMITS), plan())
    assert first is None and set(ways.values()) == {None}


def test_claims_wait_for_a_label(tmp_path):
    claims = to_label([plan()])
    assert claims[0]["question"] == "What are the trends?"
    assert [claim["true"] for claim in claims[0]["statements"]] == ["?", "?"]
    file = tmp_path / "claims.json"
    file.write_text(json.dumps(claims))
    with pytest.raises(SystemExit, match="no label yet"):
        load("claims", tmp_path)
    for claim, label in zip(claims[0]["statements"], (True, None), strict=True):
        claim["true"] = label
    file.write_text(json.dumps(claims))
    assert load("claims", tmp_path)[0][1] == [True, None]
