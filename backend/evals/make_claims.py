"""Let the lead agent write claims for real questions, so the owner can label them.

uv run python -m evals.make_claims          shows the questions and the cost
uv run python -m evals.make_claims --run    writes to_label.json (costs about a cent)

The owner labels them before any agent has judged them, so its verdicts can't influence the labels.
"""

import argparse
import asyncio
import json
from decimal import Decimal

from app.agents import CannotResearch, Run, make_plan
from app.budget import RunBudget
from app.config import Settings
from app.models import Models
from app.search import Tavily
from app.steps import AuditTrail
from app.tracing import turn_on_tracing
from app.types import Plan
from evals.second_look import FOLDER

QUESTIONS = [
    "Should a student in India learn Java or Python first to get a software job?",
    "Is it better to buy or rent a flat in Bengaluru right now?",
    "How has air pollution in Delhi changed in the last five years?",
    "Are electric scooters cheaper to own than petrol scooters in India?",
    "Does working from home make people more or less productive?",
    "Why has the price of gold gone up so much?",
    "Is AI taking the jobs of junior software developers?",
    "Do smartphones make teenagers sleep worse?",
    "How far has India come with making its own computer chips?",
    "Is solar or nuclear power the cheaper way for India to make more electricity?",
]
MOST_COST_USD = Decimal("0.05")


def to_label(plans: list[Plan]) -> list[dict]:
    return [
        {
            "question": plan.question,
            "statements": [
                {
                    "text": finding.text,
                    "true": "?",
                    "for": finding.search_for,
                    "against": finding.search_against,
                    "basis": "",
                }
                for finding in plan.findings
            ],
        }
        for plan in plans
    ]


async def main(run_it: bool) -> None:
    print(f"{len(QUESTIONS)} questions, up to {3 * len(QUESTIONS)} claims:")
    print("\n".join(f"- {question}" for question in QUESTIONS))
    print(f"Searches: {len(QUESTIONS)}. AI: about 1 cent, at most ${MOST_COST_USD}.")
    if not run_it:
        print("Nothing was run. Add --run to run it.")
        return
    file = FOLDER / "to_label.json"
    if file.exists():
        raise SystemExit(f"{file} exists already. Move it away first, so no labels are lost.")
    settings = Settings()
    turn_on_tracing(settings)
    models, engine = Models(settings), Tavily(settings)
    plans, cost = [], Decimal(0)
    for question in QUESTIONS:
        if cost + settings.run.max_cost_usd / 5 > MOST_COST_USD:
            print("Stopped: it would cost more than planned.")
            break
        budget = RunBudget(settings.run)
        try:
            run = Run(settings, budget, models, engine, AuditTrail())
            plans.append(await make_plan(run, question))
        except CannotResearch as reason:
            print(f"Skipped: {question} ({reason})")
        finally:
            cost += budget.usage.cost_usd
    file.write_text(json.dumps(to_label(plans), indent=2, ensure_ascii=False) + "\n")
    print(f"Cost: ${cost:.4f}. {sum(len(p.findings) for p in plans)} claims saved in {file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Make claims for the owner to label.")
    parser.add_argument("--run", action="store_true", help="really run it; costs money")
    asyncio.run(main(parser.parse_args().run))
