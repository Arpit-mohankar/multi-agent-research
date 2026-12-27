"""The database tables. After a change: uv run alembic revision --autogenerate -m "what changed" """

from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Numeric
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class Status(StrEnum):
    PLANNING = "planning"
    WAITING = "waiting"  # for the user's approval
    RUNNING = "running"
    DONE = "done"
    REFUSED = "refused"  # can't be researched; `problem` says why
    FAILED = "failed"  # our fault, so it doesn't use up one of the user's questions
    CANCELLED = "cancelled"
    EXPIRED = "expired"  # nobody approved the plan in time


ACTIVE = (Status.PLANNING, Status.RUNNING)


def now() -> datetime:
    return datetime.now(UTC)


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    google_id: str = Field(unique=True)
    email: str
    name: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))


class Job(SQLModel):
    """What a question and a follow-up have in common."""

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    text: str
    status: str
    problem: str = ""  # for the user, when it was refused or failed
    report: dict[str, Any] | None = Field(default=None, sa_type=JSONB)

    searches: int = 0
    ai_calls: int = 0
    second_looks: int = 0
    seconds: float = 0
    cost_usd: Decimal = Field(default=Decimal(0), sa_type=Numeric(12, 8))

    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True), index=True)
    started_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True), index=True)
    finished_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class Question(Job, table=True):
    __tablename__ = "questions"

    user_id: int = Field(foreign_key="users.id", index=True)
    parent_id: UUID | None = Field(default=None, foreign_key="questions.id")  # digs deeper into it
    plan: dict[str, Any] | None = Field(default=None, sa_type=JSONB)
    planned_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    is_shared: bool = Field(default=False, sa_column_kwargs={"server_default": "false"})


class FollowUp(Job, table=True):
    __tablename__ = "follow_ups"

    question_id: UUID = Field(foreign_key="questions.id", index=True)


class SavedStep(SQLModel, table=True):
    """The audit trail."""

    __tablename__ = "steps"

    id: int | None = Field(default=None, primary_key=True)
    question_id: UUID = Field(foreign_key="questions.id", index=True)
    follow_up_id: UUID | None = Field(default=None, foreign_key="follow_ups.id")
    seconds: float
    who: str
    text: str
    details: dict[str, Any] = Field(default_factory=dict, sa_type=JSONB)
