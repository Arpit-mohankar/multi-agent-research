"""Is the skeptic worth keeping? The same first round, then three different second looks.

uv run python -m evals.skeptic                 shows the cost and the rule
uv run python -m evals.skeptic --repeat 2 --run    runs it (costs money)

no skeptic: only the extra search for statements the judge could not decide.
skeptic:    what the site does today.
stricter:   the same, with one general rule more for the skeptic and the judge.

All three start from the same first verdicts and share the extra search, so a difference comes from
the skeptic and not from luck. Statements: tempting.json, written for this test, and claims.json,
written by the lead agent and labelled by the owner. "true": null means unclear: not counted.
"""

import argparse
import asyncio
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from app import prompts
from app.agents import Run, judge, read_pages
from app.budget import RunBudget
from app.cli import RUNS_FOLDER
from app.config import RunLimits, Settings
from app.models import Models
from app.search import SearchCache, Tavily
from app.sources import without_copies
from app.steps import AuditTrail
from app.tracing import turn_on_tracing
from app.types import Evidence, Judgement, Plan
from evals.second_look import FOLDER, WEEK, load, measure

NO_SKEPTIC, SKEPTIC, STRICTER = "no skeptic", "skeptic", "stricter"
TESTS = ("tempting", "claims")
AT_THE_SAME_TIME = 4
MOST_COST_USD = Decimal("0.80")

# Three second looks cost more than one, so the limits of a normal question are too low here.
LIMITS = RunLimits(max_searches=12, max_ai_calls=60, max_seconds=600, max_cost_usd=Decimal("0.10"))

STRICT_RULE = """
Evidence against a statement must show that the statement itself is wrong. News from before an
event, such as a delay, a plan or a doubt, is not evidence that it didn't happen. General criticism,
or a limit of a study that doesn't change its result, is not enough either.
"""

# The rule, fixed on 2026-12-29 before the first run. Counted over both rounds together.
CATCHES_AT_LEAST = 3  # fewer false statements let through than without a skeptic
FROM_AT_LEAST = 2  # different statements, so one lucky case doesn't decide
TRUE_LOST_AT_MOST = 1  # true statements no longer accepted; none may be newly rejected


@dataclass
class Result:
    text: str
    true: bool | None
    first: str
    verdicts: dict[str, str] = field(default_factory=dict)
    reasons: dict[str, str] = field(default_factory=dict)


def passes(results: list[Result], way: str) -> bool:
    """Is this skeptic worth keeping, compared with having none?"""
    counted = [r for r in results if r.true is not None]
    without = measure([(r.true, r.verdicts[NO_SKEPTIC]) for r in counted])
    with_it = measure([(r.true, r.verdicts[way]) for r in counted])
    caught = {
        r.text
        for r in counted
        if not r.true and r.verdicts[NO_SKEPTIC] == "holds_up" != r.verdicts[way]
    }
    return (
        without["let through"] - with_it["let through"] >= CATCHES_AT_LEAST
        and len(caught) >= FROM_AT_LEAST
        and without["accepted"] - with_it["accepted"] <= TRUE_LOST_AT_MOST
        and with_it["wrongly rejected"] <= without["wrongly rejected"]
    )


def decide(results: list[Result]) -> str:
    """The way to use from now on. The better one if both skeptics pass, none if neither does."""

    def quality(way: str) -> tuple[int, int, bool]:
        counted = measure([(r.true, r.verdicts[way]) for r in results if r.true is not None])
        return -counted["let through"], counted["accepted"], way == STRICTER

    good = [way for way in (SKEPTIC, STRICTER) if passes(results, way)]
    return max(good, key=quality) if good else NO_SKEPTIC


async def three_ways(run: Run, plan: Plan) -> tuple[Judgement | None, dict[str, Judgement | None]]:
    """The first verdicts, and the final ones for each way."""

    async def gather(jobs) -> tuple[list[Evidence], dict[int, str]]:
        """jobs: name, instructions, statement, search, extra text"""
        found = await asyncio.gather(
            *(
                read_pages(run, f"{who} {n + 1}", instructions, n, plan.findings[n], query, extra)
                for who, instructions, n, query, extra in jobs
            )
        )
        evidence = [item for items, _ in found for item in items]
        concerns = {job[2]: concern for job, (_, concern) in zip(jobs, found, strict=True)}
        return evidence, concerns

    start, _ = await gather(
        [
            ("Research agent", prompts.RESEARCHER, n, finding.search_for, "")
            for n, finding in enumerate(plan.findings)
        ]
    )
    start = without_copies(start)
    first = await judge(run, plan, start, {})
    if first is None:
        return None, dict.fromkeys((NO_SKEPTIC, SKEPTIC, STRICTER))

    extra, _ = await gather(
        [
            (
                "Extra search",
                prompts.EXTRA,
                v.finding,
                v.missing,
                f"What is missing: {v.missing}\n\n",
            )
            for v in first.verdicts
            if v.verdict == "not_enough_evidence" and v.missing.strip()
        ]
    )
    accepted = [v.finding for v in first.verdicts if v.verdict == "holds_up"]

    async def finish(more: list[Evidence], concerns: dict[int, str], rule: str) -> Judgement | None:
        evidence = without_copies([*start, *more, *extra])
        if len(evidence) == len(start):  # as in graph.py: nothing new, so nothing to judge again
            return first
        return await judge(run, plan, evidence, concerns, prompts.JUDGE + rule)

    async def with_skeptic(rule: str) -> Judgement | None:
        jobs = []
        for n in accepted:
            so_far = "\n".join(f"- {i.words} ({i.title})" for i in start if i.finding == n)
            text = f"<evidence_found_so_far>\n{so_far}\n</evidence_found_so_far>\n\n"
            query = plan.findings[n].search_against
            jobs.append(("Skeptic agent", prompts.SKEPTIC + rule, n, query, text))
        return await finish(*await gather(jobs), rule)

    none = await finish([], {}, "")
    # Nothing accepted means no work for a skeptic: the same input shouldn't be judged twice.
    today = await with_skeptic("") if accepted else none
    stricter = await with_skeptic(STRICT_RULE) if accepted else none
    return first, {NO_SKEPTIC: none, SKEPTIC: today, STRICTER: stricter}


@dataclass
class Spent:
    cost_usd: Decimal = Decimal(0)
    searches: int = 0
    failures: int = 0


async def judge_all(settings: Settings, cases, spent: Spent) -> list[Result]:
    models, engine = Models(settings), Tavily(settings)
    cache = SearchCache(RUNS_FOLDER / "eval-searches", keep_seconds=WEEK)
    places = asyncio.Semaphore(AT_THE_SAME_TIME)

    async def one(plan: Plan, truth: list[bool | None]) -> list[Result]:
        async with places:
            if spent.cost_usd + LIMITS.max_cost_usd * AT_THE_SAME_TIME > MOST_COST_USD:
                raise SystemExit("Stopped: the eval would cost more than planned.")
            budget, trail = RunBudget(LIMITS), AuditTrail()
            try:
                first, ways = await three_ways(
                    Run(settings, budget, models, engine, trail, cache), plan
                )
            finally:
                spent.cost_usd += budget.usage.cost_usd
                spent.searches += budget.usage.searches
                spent.failures += sum("failed" in step.text for step in trail.steps)

        def verdict(judgement: Judgement | None, n: int) -> tuple[str, str]:
            if judgement is None:
                return "no_verdict", ""
            return judgement.verdicts[n].verdict, judgement.verdicts[n].reason

        return [
            Result(
                finding.text,
                truth[n],
                verdict(first, n)[0],
                {way: verdict(judgement, n)[0] for way, judgement in ways.items()},
                {way: verdict(judgement, n)[1] for way, judgement in ways.items()},
            )
            for n, finding in enumerate(plan.findings)
        ]

    groups = await asyncio.gather(*(one(*case) for case in cases))
    return [result for group in groups for result in group]


def show(results: list[Result]) -> dict[str, dict[str, int]]:
    counted = [r for r in results if r.true is not None]
    measured = {"first verdicts": measure([(r.true, r.first) for r in counted])}
    for way in (NO_SKEPTIC, SKEPTIC, STRICTER):
        measured[way] = measure([(r.true, r.verdicts[way]) for r in counted])
    print(f"\n{'':18}" + "".join(f"{name:>16}" for name in measured))
    for label in measured[SKEPTIC]:
        print(f"{label:18}" + "".join(f"{numbers[label]:>16}" for numbers in measured.values()))
    print("\nWhere the three ways differ:")
    different = Counter(
        (r.true, r.text, *r.verdicts.values()) for r in results if len(set(r.verdicts.values())) > 1
    )
    for (true, text, *verdicts), times in different.items():
        print(f"  {times}x {true}: {text}\n      {' | '.join(verdicts)}")
    return measured


async def main(repeat: int, run_it: bool) -> None:
    tests = [test for test in TESTS if (FOLDER / f"{test}.json").exists()]
    cases, settings = [case for test in tests for case in load(test)], Settings()
    truth = [value for _, values in cases for value in values]
    print(
        f"{', '.join(tests)}: {len(truth)} statements in {len(cases)} questions, {repeat} times "
        f"({truth.count(False)} false, {truth.count(True)} true, {truth.count(None)} unclear)."
    )
    print(
        f"Searches: about {2 * len(truth)}, at most {len(truth) * (1 + repeat)}. "
        f"AI: stops before ${MOST_COST_USD}."
    )
    print(
        f"A skeptic is kept only if it lets through at least {CATCHES_AT_LEAST} fewer false "
        f"statements than no skeptic,\nfrom at least {FROM_AT_LEAST} different ones, loses at most "
        f"{TRUE_LOST_AT_MOST} true one and rejects no more true ones."
    )
    if "claims" not in tests:
        print("claims.json is missing: the claims labelled by the owner aren't part of this yet.")
    if not run_it:
        print("Nothing was run. Add --run to run it.")
        return
    turn_on_tracing(settings)
    spent, results = Spent(), []
    try:
        for _ in range(repeat):
            results += await judge_all(settings, cases, spent)
    finally:
        if results:
            saved = {
                "date": f"{datetime.now():%Y-%m-%d}",
                "models": [settings.agent_model, settings.checker_model],
                "cost_usd": str(spent.cost_usd),
                "searches": spent.searches,
                "failures": spent.failures,
                "repeated": repeat,
                "tests": tests,
                "measured": show(results),
                "decision": decide(results),
                "results": [vars(result) for result in results],
            }
            file = FOLDER / "results" / f"{datetime.now():%Y-%m-%d-%H%M}-skeptic.json"
            file.write_text(json.dumps(saved, indent=2, ensure_ascii=False) + "\n")
            print(f"\nBy the rule: {saved['decision']}. Saved in {file}")
        print(f"Cost: ${spent.cost_usd:.4f}, {spent.searches} searches, {spent.failures} failures.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Is the skeptic worth keeping?")
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument("--run", action="store_true", help="really run it; costs money")
    arguments = parser.parse_args()
    asyncio.run(main(arguments.repeat, arguments.run))
