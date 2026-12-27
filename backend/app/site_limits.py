"""Decides whether a new question may start. The numbers will come from the database (phase 2)."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.config import RunLimits, SiteLimits


class Refusal(StrEnum):
    USER_LIMIT = "user_limit"
    HOURLY_LIMIT = "hourly_limit"
    DAILY_COST = "daily_cost"


@dataclass(frozen=True)
class SiteUsage:
    questions_by_user: int
    questions_last_hour: int
    questions_running: int
    cost_usd_today: Decimal  # finished questions only


def refusal(usage: SiteUsage, site: SiteLimits, run: RunLimits) -> Refusal | None:
    if usage.questions_by_user >= site.questions_per_user:
        return Refusal.USER_LIMIT
    if usage.questions_last_hour >= site.questions_per_hour:
        return Refusal.HOURLY_LIMIT
    # Running questions and the new one count at their full limit, so the cap holds even if all
    # of them use everything they may.
    could_spend = (usage.questions_running + 1) * run.max_cost_usd
    if usage.cost_usd_today + could_spend > site.max_cost_usd_per_day:
        return Refusal.DAILY_COST
    return None
