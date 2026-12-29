"""What the agents pass to each other."""

from typing import Literal

from pydantic import BaseModel, Field, computed_field


class Finding(BaseModel):
    """One possible answer or finding that can turn out to be wrong."""

    text: str
    search_for: str

    @computed_field
    @property
    def search_against(self) -> str:
        """Nothing uses it. Saved with a plan, because the version before this one can't read a plan
        without it, and a rollback brings that version back."""
        return ""


class LeftOutTopic(Finding):
    """A topic the plan doesn't cover, ready to swap in."""

    topic: str


class Plan(BaseModel):
    question: str
    kind: Literal["choice", "open"]
    findings: list[Finding]
    left_out: list[LeftOutTopic] = Field(default_factory=list)

    def swap(self, finding: int, topic: int) -> "Plan":
        """Exchange a finding with a left-out topic, so the number of findings stays the same."""
        findings, left_out = list(self.findings), list(self.left_out)
        old, new = findings[finding], left_out[topic]
        findings[finding] = Finding(**new.model_dump(exclude={"topic"}))
        left_out[topic] = LeftOutTopic(topic=old.text, **old.model_dump())
        return self.model_copy(update={"findings": findings, "left_out": left_out})


class Page(BaseModel):
    url: str
    title: str
    published: str | None = None
    excerpts: str = ""  # the parts the search engine found most relevant
    text: str = ""


class Evidence(BaseModel):
    finding: int  # position in the plan, from 0
    supports: bool
    point: str
    quote: str
    table_heading: str = ""  # the column names, if the quote is a row of a table
    url: str
    title: str
    published: str | None
    score: int  # 1 to 4, see sources.py

    @property
    def words(self) -> str:
        """Everything taken from the page. A table row alone doesn't say what its figures count."""
        return f"{self.table_heading}\n{self.quote}" if self.table_heading else self.quote


VerdictName = Literal["holds_up", "mixed", "does_not_hold_up", "not_enough_evidence"]
Confidence = Literal["high", "medium", "low"]


class Verdict(BaseModel):
    finding: int
    verdict: VerdictName
    confidence: Confidence
    reason: str
    missing: str = ""  # a web search that could settle it


class Judgement(BaseModel):
    verdicts: list[Verdict]
    conclusion: str
    confidence: Confidence


class Sentence(BaseModel):
    text: str
    evidence: list[int]  # numbers shown to the user, from 1


class Report(BaseModel):
    question: str
    plan: Plan
    answer: list[Sentence]
    details: dict[int, list[Sentence]]
    judgement: Judgement | None
    evidence: list[Evidence]
    would_change: str = ""
    notes: list[str] = Field(default_factory=list)  # what the reader must know, such as a limit
