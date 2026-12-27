"""The audit trail: what each agent did, in plain words. Also used to show live progress."""

import time
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field


def count(number: int, one: str) -> str:
    return f"{number} {one}" if number == 1 else f"{number} {one}s"


class AuditStep(BaseModel):
    seconds: float
    who: str
    text: str
    details: dict[str, Any] = Field(default_factory=dict)


class AuditTrail:
    def __init__(
        self, on_step: Callable[[AuditStep], None] | None = None, seconds_before: float = 0
    ) -> None:
        """`seconds_before` is what planning took, so the clock continues after the approval."""
        self.steps: list[AuditStep] = []
        self._on_step = on_step
        self._started = time.monotonic() - seconds_before

    def add(self, who: str, text: str, **details: Any) -> None:
        seconds = round(time.monotonic() - self._started, 1)
        step = AuditStep(seconds=seconds, who=who, text=text, details=details)
        self.steps.append(step)
        if self._on_step:
            self._on_step(step)
