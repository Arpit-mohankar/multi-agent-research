"""Does the skeptic help? Judge statements with a known answer, with and without it.

uv run python -m evals.skeptic hard                     shows what it would cost
uv run python -m evals.skeptic hard --repeat 2 --run    runs it (costs money)

easy: well-known myths. hard: half-true, out of date, or mostly described by people who sell it.

The lead agent is left out, because the statements are given. "Let through" is a false statement
that got the verdict "holds up": the mistake the skeptic is there to prevent.
"""

import argparse
import asyncio
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.agents import Run
from app.budget import LimitReached, RunBudget
from app.cli import RUNS_FOLDER, turn_on_tracing
from app.config import Settings
from app.graph import research
from app.models import Models
from app.search import SearchCache, Tavily
from app.steps import AuditTrail
from app.types import Finding, Plan

FOLDER = Path(__file__).parent
AT_THE_SAME_TIME = 4
MOST_COST_USD = Decimal("0.50")
WEEK = 7 * 24 * 3600


@dataclass
class Result:
    text: str
    true: bool
    verdict: str
    reason: str


def load(test: str) -> list[tuple[Plan, list[bool]]]:
    cases = []
    for item in json.loads((FOLDER / f"{test}.json").read_text()):
        findings = [
            Finding(text=s["text"], search_for=s["for"], search_against=s["against"])
            for s in item["statements"]
        ]
        plan = Plan(question=item["question"], kind="open", findings=findings)
        cases.append((plan, [s["true"] for s in item["statements"]]))
    return cases


def measure(results: list[Result]) -> dict[str, int]:
    false = [r.verdict for r in results if not r.true]
    true = [r.verdict for r in results if r.true]
    return {
        "false statements": len(false),
        "let through": false.count("holds_up"),
        "caught": false.count("does_not_hold_up"),
        "called mixed": false.count("mixed"),
        "true statements": len(true),
        "accepted": true.count("holds_up"),
        "wrongly rejected": true.count("does_not_hold_up"),
        "undecided": sum(r.verdict == "not_enough_evidence" for r in results),
    }


async def judge_all(
    settings: Settings, test: str, use_skeptic: bool, spent: list[Decimal], searches: list[int]
) -> list[Result]:
    models, engine = Models(settings), Tavily(settings)
    cache = SearchCache(RUNS_FOLDER / "eval-searches", keep_seconds=WEEK)
    places = asyncio.Semaphore(AT_THE_SAME_TIME)

    async def one(plan: Plan, truth: list[bool]) -> list[Result]:
        async with places:
            if sum(spent) + settings.run.max_cost_usd * AT_THE_SAME_TIME > MOST_COST_USD:
                raise SystemExit("Stopped: the eval would cost more than planned.")
            budget = RunBudget(settings.run)
            run = Run(
                settings, budget, models, engine, AuditTrail(), cache, use_skeptic=use_skeptic
            )
            try:
                report = await research(run, plan)
            finally:
                spent.append(budget.usage.cost_usd)
                searches.append(budget.usage.searches)
        verdicts = report.judgement.verdicts if report.judgement else []
        given = {verdict.finding: verdict for verdict in verdicts}
        return [
            Result(
                finding.text,
                truth[number],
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
    print(
        f"{count} statements in {len(cases)} questions, each with and without the skeptic, "
        f"{repeat} times."
    )
    print(
        f"Searches: {2 * count} to {2 * count + 2 * count * repeat}. AI: at most ${MOST_COST_USD}."
    )
    if not run_it:
        print("Nothing was run. Add --run to run it.")
        return
    turn_on_tracing(settings)
    spent: list[Decimal] = []
    searches: list[int] = []
    found: dict[str, list[Result]] = {"with skeptic": [], "without skeptic": []}
    try:
        for _ in range(repeat):
            for name, results in found.items():
                results += await judge_all(settings, test, name == "with skeptic", spent, searches)
    except LimitReached as stop:
        print(f"Stopped: {stop.reason}")
    finally:
        saved = {
            "date": date.today().isoformat(),
            "models": [settings.agent_model, settings.checker_model],
            "cost_usd": str(sum(spent)),
            "searches": sum(searches),
            "repeated": repeat,
            "measured": {name: measure(results) for name, results in found.items()},
            "results": {name: [vars(r) for r in results] for name, results in found.items()},
        }
        file = FOLDER / "results" / f"{date.today().isoformat()}-{test}.json"
        file.parent.mkdir(exist_ok=True)
        file.write_text(json.dumps(saved, indent=2, ensure_ascii=False) + "\n")
    for name, numbers in saved["measured"].items():
        print(f"\n{name}")
        for label, number in numbers.items():
            print(f"  {label:18} {number}")
    print(f"\nCost: ${sum(spent):.4f}, {sum(searches)} searches. Saved in {file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Does the skeptic help?")
    parser.add_argument("test", choices=["easy", "hard"])
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--run", action="store_true", help="really run it; costs money")
    arguments = parser.parse_args()
    asyncio.run(main(arguments.test, arguments.repeat, arguments.run))
