"""One function for each agent. They know nothing about the order of the work; see graph.py."""

import re
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from pydantic import BaseModel

from app import prompts
from app.ai import ask
from app.budget import RunBudget, Step
from app.config import Settings
from app.models import ModelReply, Request
from app.quotes import is_heading_of, is_on_page, unknown_numbers
from app.search import SearchCache, SearchEngine, find_pages
from app.sources import score, site
from app.steps import AuditTrail, count
from app.types import (
    Evidence,
    Finding,
    Judgement,
    Page,
    Plan,
    Sentence,
    Verdict,
)

LONGEST_PAGE_FOR_AGENT = 6000
PASSAGES_PER_SEARCH = 4


class ModelClient(Protocol):
    async def reply[T: BaseModel](self, request: Request[T]) -> ModelReply[T]: ...


@dataclass
class Run:
    """What every agent needs for one question."""

    settings: Settings
    budget: RunBudget
    models: ModelClient
    engine: SearchEngine
    trail: AuditTrail
    cache: SearchCache = field(default_factory=SearchCache)
    today: date = field(default_factory=date.today)
    retry_wait: float = 1.0

    async def ask[T: BaseModel](self, step: Step, request: Request[T]) -> T | None:
        reply = await ask(
            self.budget,
            step,
            lambda: self.models.reply(request),
            request.max_cost_usd,
            self.retry_wait,
        )
        return reply.answer if reply else None

    async def search(self, who: str, query: str) -> list[Page]:
        pages = await find_pages(query, self.engine, self.cache, self.budget, self.retry_wait)
        if pages is None:
            self.trail.add(who, f"Search failed: {query}", query=query)
            return []
        sites = [{"title": page.title, "url": page.url} for page in pages]
        self.trail.add(who, f"Searched: {query}", query=query, pages=sites)
        return pages


class CannotResearch(Exception):
    """The question can't be researched. The message is for the user."""


class ServiceDown(Exception):
    """Our side failed. The message is for the user."""


async def make_plan(run: Run, question: str, earlier: str = "") -> Plan:
    """`earlier` is the question this one digs deeper into."""
    # Without the year, the search returns older articles and the plan misses the newest figures.
    pages = await run.search(
        "Lead agent", f"{question[:300]} latest official figures {run.today:%Y}"
    )
    found = "\n\n".join(f"{page.title} ({site(page.url)})\n{page.excerpts}" for page in pages)
    answer = await run.ask(
        Step.RESEARCH,
        Request(
            model=run.settings.agent_model,
            instructions=prompts.LEAD,
            text=(
                f"Today is {run.today:%-d %B %Y}.\n\nQuestion: {question}\n\n"
                + (f"It digs deeper into an earlier question: {earlier}\n\n" if earlier else "")
                + f"<search_results>\n{found}\n</search_results>"
            ),
            answer_type=prompts.LeadAnswer,
            max_tokens=4000,
        ),
    )
    if answer is None:
        raise ServiceDown("The AI service is not answering. Please try again later.")
    if answer.cannot_research or not answer.findings:
        raise CannotResearch(answer.cannot_research or "No plan could be made for this question.")
    plan = Plan(
        question=question,
        kind="choice" if answer.is_choice else "open",
        findings=answer.findings[: run.budget.limits.max_findings],
        left_out=answer.left_out,
    )
    run.trail.add(
        "Lead agent",
        f"{plan.kind.capitalize()} question. Suggested {count(len(plan.findings), 'claim')}, "
        f"left out {count(len(plan.left_out), 'topic')}",
        findings=[finding.text for finding in plan.findings],
        left_out=[topic.topic for topic in plan.left_out],
    )
    return plan


async def read_pages(
    run: Run,
    who: str,
    instructions: str,
    number: int,
    finding: Finding,
    query: str,
    extra: str = "",
) -> tuple[list[Evidence], str]:
    """Search, let an agent pick passages, and keep only the quotes that are really there."""
    pages = await run.search(who, query)
    if not pages:
        return [], ""
    shown = "\n\n".join(
        f'<page number="{position}">\n{page.title} ({site(page.url)}, '
        f"published {page.published or 'date unknown'})\n\n{_for_agent(page)}\n</page>"
        for position, page in enumerate(pages, 1)
    )
    answer = await run.ask(
        Step.RESEARCH,
        Request(
            model=run.settings.agent_model,
            instructions=instructions,
            text=(
                f"Today is {run.today:%-d %B %Y}.\n\nStatement: {finding.text}\n\n{extra}"
                f"<pages>\n{shown}\n</pages>"
            ),
            answer_type=prompts.ReaderAnswer,
            max_tokens=4000,
        ),
    )
    if answer is None:
        run.trail.add(who, "The AI service failed, so these pages were not read")
        return [], ""

    kept: list[Evidence] = []
    rejected: list[dict[str, str]] = []
    for passage in answer.passages[:PASSAGES_PER_SEARCH]:
        if not 1 <= passage.page <= len(pages):
            rejected.append({"quote": passage.quote, "reason": "names a page that doesn't exist"})
            continue
        page = pages[passage.page - 1]
        if not is_on_page(passage.quote, f"{page.text}\n{page.excerpts}"):
            rejected.append({"quote": passage.quote, "reason": "not on the page", "url": page.url})
            continue
        heading = passage.table_heading.strip()
        if heading and not any(
            is_heading_of(heading, passage.quote, text) for text in (page.text, page.excerpts)
        ):
            reason = "not the heading above the quoted row"
            rejected.append({"quote": heading, "reason": reason, "url": page.url})
            heading = ""
        kept.append(
            Evidence(
                finding=number,
                supports=passage.supports,
                point=passage.point,
                quote=passage.quote,
                table_heading=heading,
                url=page.url,
                title=page.title,
                published=page.published,
                score=score(page.url, page.published, run.today),
            )
        )
    run.trail.add(
        who,
        f"Read {count(len(pages), 'page')}, kept {count(len(kept), 'quote')}, "
        f"rejected {len(rejected)}",
        kept=[
            item.model_dump(include={"quote", "table_heading", "url", "supports", "score"})
            for item in kept
        ],
        rejected=rejected,
        concern=answer.concern,
    )
    return kept, answer.concern


def _for_agent(page: Page) -> str:
    beginning = page.text[:LONGEST_PAGE_FOR_AGENT]
    return f"Most relevant parts:\n{page.excerpts}\n\nBeginning of the page:\n{beginning}"


def numbered(evidence: list[Evidence]) -> list[str]:
    return [
        f"[{number}] {'FOR' if item.supports else 'AGAINST'} statement {item.finding + 1}, "
        f"source score {item.score}, {site(item.url)}, "
        f"published {item.published or 'date unknown'}\n"
        f"Page: {item.title}\nQuote: {item.words}\nShows: {item.point}"
        for number, item in enumerate(evidence, 1)
    ]


async def judge(
    run: Run,
    plan: Plan,
    evidence: list[Evidence],
    concerns: dict[int, str],
    instructions: str = prompts.JUDGE,
) -> Judgement | None:
    statements = "\n".join(
        f"{number}. {finding.text}"
        + (f"\n   Skeptic's concern: {concerns[number - 1]}" if concerns.get(number - 1) else "")
        for number, finding in enumerate(plan.findings, 1)
    )
    answer = await run.ask(
        Step.JUDGE,
        Request(
            model=run.settings.checker_model,
            instructions=instructions,
            text=(
                f"Today is {run.today:%-d %B %Y}.\n\nQuestion: {plan.question}\n\n"
                f"Statements:\n{statements}\n\n<evidence>\n"
                + "\n\n".join(numbered(evidence))
                + "\n</evidence>"
            ),
            answer_type=prompts.JudgeAnswer,
            max_tokens=5000,
            effort="medium",
        ),
    )
    if answer is None:
        run.trail.add("Judge", "The AI service failed, so there is no verdict")
        return None
    given = {verdict.statement - 1: verdict for verdict in answer.verdicts}
    verdicts = []
    for number in range(len(plan.findings)):
        sides = {item.supports for item in evidence if item.finding == number}
        verdict = given.get(number)
        if verdict is None or not _has_basis(verdict.verdict, sides):
            verdicts.append(
                Verdict(
                    finding=number,
                    verdict="not_enough_evidence",
                    confidence="low",
                    reason="No usable evidence was found for a verdict.",
                    missing=verdict.missing if verdict else "",
                )
            )
        else:
            accepted = Verdict(finding=number, **verdict.model_dump(exclude={"statement"}))
            accepted.reason = _without_unknown_figures(run, accepted.reason, plan, evidence)
            verdicts.append(accepted)
    judgement = Judgement(
        verdicts=verdicts,
        conclusion=_without_unknown_figures(run, answer.conclusion, plan, evidence),
        confidence=answer.confidence,
    )
    run.trail.add(
        "Judge",
        "Verdicts: "
        + ", ".join(f"claim {v.finding + 1} {v.verdict.replace('_', ' ')}" for v in verdicts),
        **judgement.model_dump(),
    )
    return judgement


def _without_unknown_figures(run: Run, text: str, plan: Plan, evidence: list[Evidence]) -> str:
    """Empty if the judge used a figure that is in no quote. References like [3] are not figures."""
    known = [plan.question, *(finding.text for finding in plan.findings)]
    known += [f"{item.words} {item.published or ''}" for item in evidence]
    unknown = unknown_numbers(_without_references(text, range(1, len(evidence) + 1)), known)
    if not unknown:
        return text
    run.trail.add(
        "Judge",
        f"A text was removed: figure not in the evidence ({', '.join(unknown)})",
        removed=[{"sentence": text, "reason": "figure not in the evidence"}],
    )
    return ""


def _without_references(text: str, allowed: Collection[int]) -> str:
    """[3] names a piece of evidence and is not a figure, if that evidence was given."""
    return re.sub(
        r"\[(\d+(?:, ?\d+)*)\]",
        lambda found: "" if all(int(n) in allowed for n in found[1].split(",")) else found[0],
        text,
    )


def _has_basis(verdict: str, sides: set[bool]) -> bool:
    """A verdict for a side needs at least one quote on that side."""
    needed = {"holds_up": {True}, "does_not_hold_up": {False}, "mixed": set()}
    return bool(sides) and needed.get(verdict, set()) <= sides


@dataclass
class Draft:
    answer: list[Sentence]
    details: dict[int, list[Sentence]]
    would_change: str


async def write(
    run: Run, plan: Plan, evidence: list[Evidence], judgement: Judgement
) -> Draft | None:
    statements = "\n".join(
        f"{verdict.finding + 1}. {plan.findings[verdict.finding].text}\n"
        f"   Verdict: {verdict.verdict.replace('_', ' ')} ({verdict.confidence} confidence). "
        f"{verdict.reason}"
        for verdict in judgement.verdicts
    )
    answer = await run.ask(
        Step.WRITE,
        Request(
            model=run.settings.agent_model,
            instructions=prompts.WRITER,
            text=(
                f"Today is {run.today:%-d %B %Y}.\n\nQuestion: {plan.question}\n\n"
                f"Statements and verdicts:\n{statements}\n\n"
                f"Judge's conclusion ({judgement.confidence} confidence): "
                f"{judgement.conclusion}\n\n"
                "<evidence>\n" + "\n\n".join(numbered(evidence)) + "\n</evidence>"
            ),
            answer_type=prompts.WriterAnswer,
            max_tokens=5000,
            effort="medium",
        ),
    )
    if answer is None:
        run.trail.add("Writer", "The AI service failed, so there is no written report")
        return None
    details = {
        part.statement - 1: part.sentences
        for part in answer.findings
        if 1 <= part.statement <= len(plan.findings)
    }
    written = len(answer.answer) + sum(len(sentences) for sentences in details.values())
    run.trail.add("Writer", f"Wrote {count(written, 'sentence')}")
    return Draft(answer.answer, details, answer.would_change)


async def check_sentences(
    run: Run, plan: Plan, evidence: list[Evidence], draft: Draft, step: Step = Step.CHECK
) -> Draft | None:
    """The draft without unsupported sentences. None means the check itself failed."""
    asked_about = [plan.question, *(finding.text for finding in plan.findings)]
    removed: list[dict[str, str]] = []
    to_check: list[Sentence] = []

    def quotes_of(sentence: Sentence) -> list[Evidence]:
        return [evidence[n - 1] for n in sentence.evidence if 1 <= n <= len(evidence)]

    for sentence in [*draft.answer, *(s for part in draft.details.values() for s in part)]:
        quotes = quotes_of(sentence)
        known = [*asked_about, *(f"{item.words} {item.published or ''}" for item in quotes)]
        unknown = unknown_numbers(_without_references(sentence.text, sentence.evidence), known)
        if not quotes or len(quotes) < len(sentence.evidence):
            removed.append({"sentence": sentence.text, "reason": "no evidence given"})
        elif unknown:
            reason = f"number not in its evidence: {', '.join(unknown)}"
            removed.append({"sentence": sentence.text, "reason": reason})
        else:
            to_check.append(sentence)

    supported: set[int] = set()
    if to_check:
        shown = "\n\n".join(
            f"Sentence {number}: {sentence.text}\n"
            + "\n".join(
                f"- {site(item.url)}, {item.title}, {item.published or 'date unknown'}: "
                f'"{item.words}"'
                for item in quotes_of(sentence)
            )
            for number, sentence in enumerate(to_check, 1)
        )
        answer = await run.ask(
            step,
            Request(
                model=run.settings.checker_model,
                instructions=prompts.CHECKER,
                text=f"Question: {plan.question}\n\n{shown}",
                answer_type=prompts.CheckerAnswer,
                max_tokens=5000,
            ),
        )
        if answer is None:
            run.trail.add("Sentence check", "The AI service failed", removed=removed)
            return None
        results = {result.sentence: result for result in answer.results}
        for number, sentence in enumerate(to_check, 1):
            result = results.get(number)
            if result and result.supported:
                supported.add(id(sentence))
            else:
                reason = result.reason if result else "was not checked"
                removed.append({"sentence": sentence.text, "reason": reason})

    run.trail.add(
        "Sentence check",
        f"Kept {count(len(supported), 'sentence')}, removed {len(removed)}",
        removed=removed,
    )
    in_doubt = unknown_numbers(
        draft.would_change, [*asked_about, *(item.words for item in evidence)]
    )
    return Draft(
        answer=[s for s in draft.answer if id(s) in supported],
        details={
            number: [s for s in part if id(s) in supported]
            for number, part in draft.details.items()
        },
        would_change="" if in_doubt else draft.would_change,
    )
