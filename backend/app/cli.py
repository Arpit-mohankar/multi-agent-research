"""Research a question in the terminal: uv run python -m app.cli "your question" """

import argparse
import asyncio
import json
import os
import signal
import sys
from datetime import datetime
from pathlib import Path

from langsmith import traceable
from langsmith.run_trees import get_cached_client

from app.agents import CannotResearch, Run, make_plan
from app.budget import LimitReached, RunBudget, StopReason, TooManyFindings
from app.config import Settings
from app.graph import research
from app.models import Models
from app.report_text import plan_text, report_text
from app.search import SearchCache, Tavily
from app.steps import AuditStep, AuditTrail
from app.types import Plan

RUNS_FOLDER = Path(__file__).parents[1] / "runs"
CHOICES = "[a]pprove, [e]dit <number>, [s]wap <number> <left-out number>, [c]ancel: "


def show(step: AuditStep) -> None:
    print(f"{step.seconds:6.1f}s  {step.who:17}  {step.text}", flush=True)


def turn_on_tracing(settings: Settings) -> None:
    """LangGraph and LangSmith read these from the environment, not from our settings."""
    on = settings.langsmith_tracing and bool(settings.langsmith_api_key.get_secret_value())
    os.environ["LANGSMITH_TRACING"] = str(on).lower()
    if on:
        os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key.get_secret_value()
        os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project


def ask_for_approval(plan: Plan) -> Plan | None:
    while True:
        print(plan_text(plan))
        words = input(f"\n{CHOICES}").split()
        try:
            match words:
                case ["a"]:
                    return plan
                case ["c"]:
                    return None
                case ["e", number]:
                    finding = plan.findings[_position(number)]
                    for name in ("text", "search_for", "search_against"):
                        new = input(f"{name} [{getattr(finding, name)}]: ").strip()
                        if new:
                            setattr(finding, name, new)
                case ["s", number, topic]:
                    plan = plan.swap(_position(number), _position(topic))
                case _:
                    print("Type for example: a, e 2, or s 2 1")
        except (ValueError, IndexError):
            print("There is no such number.")


def _position(number: str) -> int:
    position = int(number) - 1
    if position < 0:
        raise IndexError
    return position


async def main(question: str, approve: bool) -> int:
    settings = Settings()
    turn_on_tracing(settings)
    trail = AuditTrail(show)
    cache = SearchCache(RUNS_FOLDER / "searches")
    run = Run(settings, RunBudget(settings.run), Models(settings), Tavily(settings), trail, cache)
    loop = asyncio.get_running_loop()
    try:
        loop.add_signal_handler(signal.SIGINT, run.budget.stop, StopReason.CANCELLED)
        plan = await traceable(name="Plan")(make_plan)(run, question)
        planned = run.budget.usage  # taken now: the time spent reading the plan doesn't count
        loop.remove_signal_handler(signal.SIGINT)
        if approve:
            print(plan_text(plan), "\n")
        else:
            approved = ask_for_approval(plan)
            if approved is None:
                print("Cancelled. Nothing more was spent.")
                return 0
            plan = approved
            trail.add("You", "Approved the plan")
        run.budget = RunBudget(settings.run, planned)
        loop.add_signal_handler(signal.SIGINT, run.budget.stop, StopReason.CANCELLED)
        report = await research(run, plan)
    except (CannotResearch, TooManyFindings) as problem:
        print(f"\n{problem}")
        return 1
    except LimitReached as stop:
        print(f"\nStopped: {stop.reason.replace('_', ' ')}.")
        return 1
    finally:
        get_cached_client().flush()
    print(report_text(report))
    used = run.budget.usage
    print(
        f"\nUsed: {used.searches} searches, {used.ai_calls} AI calls, {used.extra_rounds} extra "
        f"rounds, {used.seconds:.0f} s, ${used.cost_usd:.4f}"
    )
    RUNS_FOLDER.mkdir(exist_ok=True)
    file = RUNS_FOLDER / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    saved = {
        "report": report.model_dump(),
        "steps": [step.model_dump() for step in trail.steps],
        "used": {**vars(used), "cost_usd": str(used.cost_usd)},
    }
    file.write_text(json.dumps(saved, indent=2, ensure_ascii=False))
    print(f"Saved in {file}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Research a question")
    parser.add_argument("question")
    parser.add_argument("--approve", action="store_true", help="use the first plan as it is")
    arguments = parser.parse_args()
    sys.exit(asyncio.run(main(arguments.question, arguments.approve)))
