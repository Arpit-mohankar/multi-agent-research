from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.config import FollowUpLimits, RunLimits, Settings


def test_defaults_are_the_limits_in_the_plan():
    limits = RunLimits()
    assert limits.max_findings == 3
    assert limits.max_searches == 7
    assert limits.max_ai_calls == 25
    assert limits.max_second_looks == 1
    assert limits.max_retries == 2
    assert limits.max_seconds == 180
    assert limits.max_cost_usd == Decimal("0.05")


def test_one_limit_can_be_changed_from_the_environment(monkeypatch):
    monkeypatch.setenv("RUN__MAX_SEARCHES", "8")
    settings = Settings(_env_file=None)
    assert settings.run.max_searches == 8
    assert settings.run.max_ai_calls == 25


@pytest.mark.parametrize(
    "mistake",
    [
        {"max_searches": 6},
        {"max_ai_calls": 15},
        {"max_seconds": 60},
        {"max_cost_usd": "0.021"},
        {"max_cost_usd": "NaN"},
        {"max_cost_usd": "Infinity"},
        {"max_seconds": "inf"},
        {"max_retries": -1},
    ],
)
def test_limits_that_make_no_sense_are_refused(mistake):
    with pytest.raises(ValidationError):
        RunLimits(**mistake)


def test_a_follow_up_has_its_own_smaller_limits():
    limits = FollowUpLimits()
    assert limits.max_findings == 1
    assert limits.max_searches == 2
    assert limits.max_ai_calls == 10
    assert limits.max_seconds == 60
    assert limits.max_cost_usd == Decimal("0.02")


PUBLIC = {
    "site_url": "https://research.example.org",
    "session_secret": "x" * 32,
    "google_client_id": "client",
}


def test_a_public_site_can_start():
    assert not Settings(_env_file=None, **PUBLIC).is_local


@pytest.mark.parametrize(
    "mistake",
    [
        {"dev_login": True},
        {"session_secret": "short"},
        {"google_client_id": ""},
        {"site_url": "http://research.example.org"},
        {"site_url": "https://localhost.example.org", "dev_login": True},
    ],
)
def test_an_unsafe_public_site_does_not_start(mistake):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**PUBLIC, **mistake})
