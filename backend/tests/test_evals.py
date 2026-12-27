import pytest

from evals.skeptic import Result, load, measure


@pytest.mark.parametrize("test", ["easy", "hard"])
def test_statements_are_complete_and_mixed(test):
    cases = load(test)
    truth = [value for _, values in cases for value in values]
    assert len(truth) == 24
    assert truth.count(False) == 16
    assert all(len(plan.findings) == 3 for plan, _ in cases)


def test_measure():
    def result(true: bool, verdict: str) -> Result:
        return Result("", true, verdict, "")

    measured = measure(
        [
            result(False, "holds_up"),
            result(False, "does_not_hold_up"),
            result(False, "mixed"),
            result(True, "holds_up"),
            result(True, "does_not_hold_up"),
            result(True, "not_enough_evidence"),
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
