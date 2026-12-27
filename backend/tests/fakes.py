"""A model and a search engine that answer from memory. Tests never call a paid service."""

from datetime import date
from decimal import Decimal
from hashlib import sha256

from app import prompts
from app.agents import Run
from app.budget import RunBudget
from app.config import RunLimits, Settings
from app.models import ModelReply, Request
from app.steps import AuditTrail
from app.types import Finding, LeftOutTopic, Page, Plan, Sentence

PRICE = Decimal("0.001")
FACT = "Fraud made up 65 percent of all reported cases in 2023."


def finding(name: str) -> Finding:
    return Finding(
        text=f"Finding {name}", search_for=f"for {name}", search_against=f"against {name}"
    )


def plan(*names: str) -> Plan:
    left_out = [LeftOutTopic(topic="Children", **finding("C").model_dump())]
    findings = [finding(name) for name in names or ("A", "B")]
    return Plan(question="What are the trends?", kind="open", findings=findings, left_out=left_out)


def verdict(statement: int, name: str = "mixed", missing: str = "") -> prompts.JudgeVerdict:
    return prompts.JudgeVerdict(
        statement=statement, verdict=name, confidence="high", reason="Because [1].", missing=missing
    )


def judge_answer(*verdicts: prompts.JudgeVerdict) -> prompts.JudgeAnswer:
    return prompts.JudgeAnswer(
        verdicts=list(verdicts), candidates=[], conclusion="Fraud leads.", confidence="medium"
    )


class FakeSearch:
    """Every page is different, so nothing counts as a copy."""

    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str) -> list[Page]:
        self.queries.append(query)
        text = f"Intro. {FACT} Only here: {sha256(query.encode()).hexdigest()}."
        return [Page(url="https://data.gov.in/x", title=f"Report {query}", text=text)]


class FakeModels:
    """`answers` maps an answer type to a value, an error, or a list of them used one by one."""

    def __init__(self, **answers) -> None:
        self.answers = answers
        self.requests: list[Request] = []

    def asked(self, answer_type: type) -> list[Request]:
        return [request for request in self.requests if request.answer_type is answer_type]

    async def reply(self, request: Request) -> ModelReply:
        self.requests.append(request)
        name = request.answer_type.__name__
        answer = self.answers.get(name) or getattr(self, name)(request)
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(answer, Exception):
            raise answer
        return ModelReply(answer, PRICE, 100, 100)

    def LeadAnswer(self, request):
        return prompts.LeadAnswer(
            cannot_research="",
            is_choice=False,
            findings=[finding(name) for name in "ABCD"],
            left_out=[LeftOutTopic(topic="Children", **finding("E").model_dump())],
        )

    def ReaderAnswer(self, request):
        start = request.text.rindex("Only here: ")
        quote = request.text[start : request.text.index(".", start)]
        supports = request.instructions == prompts.RESEARCHER
        passage = prompts.Passage(
            page=1, quote=quote, table_heading="", point="Shows it", supports=supports
        )
        return prompts.ReaderAnswer(passages=[passage], concern="Old data")

    def JudgeAnswer(self, request):
        return judge_answer(verdict(1), verdict(2), verdict(3))

    def WriterAnswer(self, request):
        good = Sentence(text="Fraud leads.", evidence=[1])
        return prompts.WriterAnswer(
            answer=[good, Sentence(text="It rose by 900 cases.", evidence=[1])],
            findings=[prompts.WriterFinding(statement=1, sentences=[good.model_copy()])],
            would_change="Newer official figures.",
        )

    def FollowUpAnswer(self, request):
        return prompts.FollowUpAnswer(
            cannot_answer="",
            enough=True,
            answer=[Sentence(text="Fraud leads.", evidence=[1])],
            statement="",
            search_for="",
            search_against="",
        )

    def CheckerAnswer(self, request):
        count = request.text.count("\nSentence ")
        return prompts.CheckerAnswer(
            results=[
                prompts.SentenceResult(sentence=n, supported=True, reason="")
                for n in range(1, count + 1)
            ]
        )


def make_run(models=None, limits: RunLimits | None = None, **options) -> Run:
    return Run(
        settings=Settings(_env_file=None),
        budget=RunBudget(limits or RunLimits()),
        models=models or FakeModels(),
        engine=options.pop("engine", None) or FakeSearch(),
        trail=AuditTrail(),
        today=date(2026, 12, 27),
        retry_wait=0,
        **options,
    )
