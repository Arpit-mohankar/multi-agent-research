"""Does the second look help? Judge statements with a known answer, before and after it.

uv run python -m evals.second_look hard                     shows what it would cost
uv run python -m evals.second_look hard --repeat 2 --run    runs it (costs money)

easy: well-known myths. hard: half-true, out of date, or mostly described by people who sell it.
tempting: chosen to mislead, with many pages on the wrong side. claims: written by the lead agent
for real questions and labelled by the owner; "true": null means unclear and is not counted.

The lead agent is left out, because the statements are given. "Let through" is a false statement
that got the verdict "holds up".

"against" in the statements was the search of a skeptic, tested and removed on 2026-12-30. The code
of that test is evals/skeptic.py in commit 4c16fc6, its result is in results/.
"""

import argparse
import asyncio
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from app.agents import Run
from app.budget import LimitReached, RunBudget
from app.cli import RUNS_FOLDER
from app.config import Settings
from app.graph import research
from app.models import Models
from app.search import SearchCache, Tavily
from app.steps import AuditStep, AuditTrail
from app.tracing import turn_on_tracing
from app.types import Finding, Plan

FOLDER = Path(__file__).parent
TESTS = ["easy", "hard", "tempting", "claims"]
AT_THE_SAME_TIME = 4
MOST_COST_USD = Decimal("0.50")
WEEK = 7 * 24 * 3600


@dataclass
class Result:
    text: str
    true: bool | None  # None: unclear, not counted
    first: str  # the verdict before the second look
    verdict: str
    reason: str


def load(test: str, folder: Path = FOLDER) -> list[tuple[Plan, list[bool | None]]]:
    cases = []
    for item in json.loads((folder / f"{test}.json").read_text()):
        if any(s["true"] not in (True, False, None) for s in item["statements"]):
            raise SystemExit(f"{test}.json: a statement has no label yet ({item['question']})")
        findings = [Finding(text=s["text"], search_for=s["for"]) for s in item["statements"]]
        plan = Plan(question=item["question"], kind="open", findings=findings)
        cases.append((plan, [s["true"] for s in item["statements"]]))
    return cases


def measure(verdicts: list[tuple[bool, str]]) -> dict[str, int]:
    """Each statement as (is it true, what the judge said)."""
    false = [verdict for is_true, verdict in verdicts if not is_true]
    true = [verdict for is_true, verdict in verdicts if is_true]
    return {
        "false statements": len(false),
        "let through": false.count("holds_up"),
        "caught": false.count("does_not_hold_up"),
        "called mixed": false.count("mixed"),
        "true statements": len(true),
        "accepted": true.count("holds_up"),
        "wrongly rejected": true.count("does_not_hold_up"),
        "undecided": (false + true).count("not_enough_evidence"),
    }


def first_verdicts(steps: list[AuditStep]) -> dict[int, str]:
    for step in steps:
        if step.who == "Judge" and "verdicts" in step.details:
            return {v["finding"]: v["verdict"] for v in step.details["verdicts"]}
    return {}


def searches_needed(steps: list[AuditStep]) -> int:
    """Saved results count too: a user's question would have to pay for them."""
    return sum("query" in step.details for step in steps)


@dataclass
class Spent:
    cost_usd: Decimal = Decimal(0)
    searches: int = 0  # paid for in this eval
    searches_needed: int = 0


async def judge_all(settings: Settings, test: str, spent: Spent) -> list[Result]:
    models, engine = Models(settings), Tavily(settings)
    cache = SearchCache(RUNS_FOLDER / "eval-searches", keep_seconds=WEEK)
    places = asyncio.Semaphore(AT_THE_SAME_TIME)

    async def one(plan: Plan, truth: list[bool | None]) -> list[Result]:
        async with places:
            if spent.cost_usd + settings.run.max_cost_usd * AT_THE_SAME_TIME > MOST_COST_USD:
                raise SystemExit("Stopped: the eval would cost more than planned.")
            budget, trail = RunBudget(settings.run), AuditTrail()
            try:
                report = await research(Run(settings, budget, models, engine, trail, cache), plan)
            finally:
                spent.cost_usd += budget.usage.cost_usd
                spent.searches += budget.usage.searches
                spent.searches_needed += searches_needed(trail.steps)
        first = first_verdicts(trail.steps)
        verdicts = report.judgement.verdicts if report.judgement else []
        given = {verdict.finding: verdict for verdict in verdicts}
        return [
            Result(
                finding.text,
                truth[number],
                first.get(number, "no_verdict"),
                given[number].verdict if number in given else "no_verdict",
                given[number].reason if number in given else "",
            )
            for number, finding in enumerate(plan.findings)
        ]

    groups = await asyncio.gather(*(one(*case) for case in load(test)))
    return [result for group in groups for result in group]


async def main(test: str, repeat: int, run_it: bool) -> None:
    cases, settings = load(test), Settings()
    count = sum(len(truth) for _, truth in cases)
    print(f"{count} statements in {len(cases)} questions, {repeat} times.")
    print(
        f"Searches: about {count + count * repeat} at most, fewer if results from the last week "
        f"are saved. AI: at most ${MOST_COST_USD}."
    )
    if not run_it:
        print("Nothing was run. Add --run to run it.")
        return
    turn_on_tracing(settings)
    spent, results = Spent(), []
    try:
        for _ in range(repeat):
            results += await judge_all(settings, test, spent)
    except LimitReached as stop:
        print(f"Stopped: {stop.reason}")
    finally:
        counted = [r for r in results if r.true is not None]
        measured = {
            "before the second look": measure([(r.true, r.first) for r in counted]),
            "after the second look": measure([(r.true, r.verdict) for r in counted]),
        }
        saved = {
            "date": f"{datetime.now():%Y-%m-%d}",
            "models": [settings.agent_model, settings.checker_model],
            "cost_usd": str(spent.cost_usd),
            "searches": spent.searches,
            "searches_needed": spent.searches_needed,
            "repeated": repeat,
            "questions": len(results) // settings.run.max_findings,
            "measured": measured,
            "results": [vars(result) for result in results],
        }
        file = FOLDER / "results" / f"{datetime.now():%Y-%m-%d-%H%M}-{test}-second-look.json"
        file.write_text(json.dumps(saved, indent=2, ensure_ascii=False) + "\n")
    for name, numbers in measured.items():
        print(f"\n{name}")
        for label, number in numbers.items():
            print(f"  {label:18} {number}")
    print("\nChanged by the second look:")
    for r in results:
        if r.first != r.verdict:
            label = "unclear" if r.true is None else str(r.true).lower()
            print(f"  {r.first} -> {r.verdict} ({label}): {r.text}")
    print(
        f"\nCost: ${spent.cost_usd:.4f}, {spent.searches} searches paid, "
        f"{spent.searches_needed} needed. Saved in {file}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Does the second look help?")
    parser.add_argument("test", choices=TESTS)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--run", action="store_true", help="really run it; costs money")
    arguments = parser.parse_args()
    asyncio.run(main(arguments.test, arguments.repeat, arguments.run))
