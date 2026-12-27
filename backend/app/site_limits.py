"""Decides whether something new may start. Call it while holding the lock in questions.py."""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from enum import StrEnum

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, func, select

from app.config import SiteLimits
from app.tables import ACTIVE, FollowUp, Question, Status, now


class Refusal(StrEnum):
    USER_LIMIT = "user_limit"
    HOURLY_LIMIT = "hourly_limit"
    DAILY_COST = "daily_cost"


@dataclass(frozen=True)
class SiteUsage:
    questions_by_user: int
    questions_last_hour: int
    cost_usd_today: Decimal  # what is running counts at its full limit


def refusal(usage: SiteUsage, site: SiteLimits, could_cost: Decimal) -> Refusal | None:
    if usage.questions_by_user >= site.questions_per_user:
        return Refusal.USER_LIMIT
    if usage.questions_last_hour >= site.questions_per_hour:
        return Refusal.HOURLY_LIMIT
    return cost_refusal(usage.cost_usd_today, site, could_cost)


def cost_refusal(today: Decimal, site: SiteLimits, could_cost: Decimal) -> Refusal | None:
    """Counts the new work at its full limit too, so the cap holds even if all of it is used."""
    return Refusal.DAILY_COST if today + could_cost > site.max_cost_usd_per_day else None


async def questions_by_user(session: AsyncSession, user_id: int) -> int:
    """Cancelled and expired plans count: a search was paid for them. Our own failures don't."""
    return await _one(
        session,
        select(func.count()).where(
            col(Question.user_id) == user_id, col(Question.status) != Status.FAILED
        ),
    )


async def questions_last_hour(session: AsyncSession) -> int:
    hour_ago = now() - timedelta(hours=1)
    return await _one(session, select(func.count()).where(col(Question.created_at) > hour_ago))


async def cost_today(session: AsyncSession, most: dict[type, Decimal]) -> Decimal:
    """`most` is what one running question and one running follow-up may cost."""
    midnight = now().replace(hour=0, minute=0, second=0, microsecond=0)
    total = Decimal(0)
    for table in (Question, FollowUp):
        active = col(table.status).in_(ACTIVE)
        spent = select(func.coalesce(func.sum(table.cost_usd), 0)).where(
            col(table.started_at) >= midnight, ~active
        )
        running = select(func.count()).select_from(table).where(active)
        total += await _one(session, spent) + await _one(session, running) * most[table]
    return total


async def _one(session: AsyncSession, query):
    return (await session.execute(query)).scalar_one()
