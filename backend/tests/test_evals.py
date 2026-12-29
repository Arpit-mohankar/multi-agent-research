import json

import pytest
from fakes import plan

from app.steps import AuditStep
from evals.make_claims import to_label
from evals.second_look import first_verdicts, load, measure, searches_needed


@pytest.mark.parametrize("test", ["easy", "hard"])
def test_statements_are_complete_and_mixed(test):
    cases = load(test)
    truth = [value for _, values in cases for value in values]
    assert len(truth) == 24
    assert truth.count(False) == 16
    assert all(len(plan.findings) == 3 for plan, _ in cases)


def test_the_misleading_statements_are_half_true():
    truth = [value for _, values in load("tempting") for value in values]
    assert (truth.count(False), truth.count(True)) == (12, 12)


def test_claims_wait_for_a_label(tmp_path):
    claims = to_label([plan()])
    assert [claim["true"] for claim in claims[0]["statements"]] == ["?", "?"]
    file = tmp_path / "claims.json"
    file.write_text(json.dumps(claims))
    with pytest.raises(SystemExit, match="no label yet"):
        load("claims", tmp_path)
    for claim, label in zip(claims[0]["statements"], (True, None), strict=True):
        claim["true"] = label
    file.write_text(json.dumps(claims))
    assert load("claims", tmp_path)[0][1] == [True, None]


def test_measure():
    measured = measure(
        [
            (False, "holds_up"),
            (False, "does_not_hold_up"),
            (False, "mixed"),
            (True, "holds_up"),
            (True, "does_not_hold_up"),
            (True, "not_enough_evidence"),
        ]
    )
    assert measured == {
        "false statements": 3,
        "let through": 1,
        "caught": 1,
        "called mixed": 1,
        "true statements": 3,
        "accepted": 1,
        "wrongly rejected": 1,
        "undecided": 1,
    }


def test_first_verdicts_and_searches_come_from_the_audit_trail():
    def step(who: str, **details) -> AuditStep:
        return AuditStep(seconds=0, who=who, text="", details=details)

    def judged(verdict: str) -> AuditStep:
        return step("Judge", verdicts=[{"finding": 0, "verdict": verdict}])

    steps = [step("Research agent 1", query="a", pages=[]), step("Judge"), judged("holds_up")]
    steps += [step("Extra search 1", query="b"), judged("mixed")]
    assert first_verdicts(steps) == {0: "holds_up"}
    assert searches_needed(steps) == 2
    assert first_verdicts([]) == {}
