"""The order of the work after the plan is approved, as a LangGraph graph.

research (one per finding) -> judge -> second look, once at most -> judge -> write -> end

The second look is an extra search for each finding the judge could not decide. A skeptic that
searched against each finding that holds up was tested and removed: docs/PROGRESS.md, 2026-12-30.
"""

from operator import add
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Send

from app import agents, prompts
from app.agents import Run
from app.budget import LimitReached, StopReason
from app.sources import without_copies
from app.steps import count
from app.types import Evidence, Judgement, Plan, Report

LIMIT_NOTES = {
    StopReason.SEARCHES: "the limit for web searches",
    StopReason.AI_CALLS: "the limit for AI calls",
    StopReason.TIME: "the time limit",
    StopReason.COST: "the cost limit",
    StopReason.NO_SEARCH_CREDIT: "the end of this month's web searches",
}


class State(TypedDict, total=False):
    plan: Plan
    evidence: Annotated[list[Evidence], add]
    judgement: Judgement | None
    judged: int  # how much evidence the last judgement was based on
    second_judging_failed: bool
    report: Report


class ForFinding(TypedDict):
    plan: Plan
    number: int
    missing: str  # what the extra search looks for


async def _gather(
    run: Run, who: str, instructions: str, task: ForFinding, query: str, extra=""
) -> list[Evidence]:
    """An agent that reaches a limit simply finds nothing more. A stop ends the whole run."""
    try:
        return await agents.read_pages(
            run,
            who,
            instructions,
            task["number"],
            task["plan"].findings[task["number"]],
            query,
            extra,
        )
    except LimitReached as limit:
        if run.budget.stopped:
            raise
        run.trail.add(who, f"Stopped by a limit: {limit.reason.replace('_', ' ')}")
        return []


def _start(state: State) -> list[Send]:
    plan = state["plan"]
    return [
        Send("research", ForFinding(plan=plan, number=number, missing=""))
        for number in range(len(plan.findings))
    ]


async def _research(task: ForFinding, runtime: Runtime[Run]) -> dict[str, Any]:
    number = task["number"]
    evidence = await _gather(
        runtime.context,
        f"Research agent {number + 1}",
        prompts.RESEARCHER,
        task,
        task["plan"].findings[number].search_for,
    )
    return {"evidence": evidence}


async def _extra(task: ForFinding, runtime: Runtime[Run]) -> dict[str, Any]:
    evidence = await _gather(
        runtime.context,
        f"Extra search {task['number'] + 1}",
        prompts.EXTRA,
        task,
        task["missing"],
        f"What is missing: {task['missing']}\n\n",
    )
    return {"evidence": evidence}


async def _judge(state: State, runtime: Runtime[Run]) -> dict[str, Any]:
    run, first = runtime.context, state.get("judgement")
    evidence = without_copies(state.get("evidence", []))
    if len(evidence) == state.get("judged", 0):
        if evidence:
            run.trail.add("Judge", "Nothing new was found, so the verdicts stay the same")
        return {}
    copies = len(state["evidence"]) - len(evidence)
    if copies:
        run.trail.add("Judge", f"Ignored {count(copies, 'repeated quote')}")
    try:
        judgement = await agents.judge(run, state["plan"], evidence)
    except LimitReached:
        if run.budget.stopped:
            raise
        judgement = None
    if judgement is None and first:
        return {"second_judging_failed": True}
    return {"judgement": judgement, "judged": len(evidence)}


def _after_judge(state: State, runtime: Runtime[Run]) -> list[Send] | str:
    """The one second look: fill the gap where the judge could not decide."""
    judgement = state.get("judgement")
    tasks = [
        Send(
            "extra",
            ForFinding(plan=state["plan"], number=verdict.finding, missing=verdict.missing),
        )
        for verdict in (judgement.verdicts if judgement else [])
        if verdict.verdict == "not_enough_evidence" and verdict.missing.strip()
    ]
    if not tasks or not runtime.context.budget.start_second_look():
        return "write"
    numbers = ", ".join(str(task.arg["number"] + 1) for task in tasks)
    runtime.context.trail.add("Judge", f"Asked for a second look at claim {numbers}")
    return tasks


async def _write(state: State, runtime: Runtime[Run]) -> dict[str, Any]:
    run, plan = runtime.context, state["plan"]
    evidence = without_copies(state.get("evidence", []))
    judgement = state.get("judgement")
    report = Report(
        question=plan.question,
        plan=plan,
        answer=[],
        details={},
        judgement=judgement,
        evidence=evidence,
    )
    if not evidence:
        report.notes.append("No usable evidence was found on the web, so there is no answer.")
    elif judgement is None:
        report.notes.append("The judge could not finish. This is the evidence without a verdict.")
    else:
        await _write_checked(run, plan, evidence, judgement, report)
    if state.get("second_judging_failed"):
        report.notes.append(
            "The judge could not finish the second look, so the verdicts rest on the first round. "
            "The evidence found later is shown but was not weighed."
        )
    if run.budget.cut_short_by:
        limit = LIMIT_NOTES[run.budget.cut_short_by]
        report.notes.append(f"Stopped at {limit}, so the evidence is incomplete.")
    return {"report": report}


async def _write_checked(run, plan, evidence, judgement, report: Report) -> None:
    """Fills the report. If a step fails, the verdicts and the evidence are still shown."""
    checked = None
    try:
        draft = await agents.write(run, plan, evidence, judgement)
        if draft:
            checked = await agents.check_sentences(run, plan, evidence, draft)
    except LimitReached:
        if run.budget.stopped:
            raise
    if checked is None:
        report.notes.append(
            "The written part could not be finished or checked, so only the verdicts are shown."
        )
        return
    report.answer = checked.answer
    report.details = checked.details
    report.would_change = checked.would_change
    if not checked.answer:
        report.notes.append(
            "No sentence of the summary passed the check, so only the conclusion is shown."
        )


def build_graph():
    graph = StateGraph(State, context_schema=Run)
    graph.add_node("research", _research)
    graph.add_node("judge", _judge)
    graph.add_node("extra", _extra)
    graph.add_node("write", _write)
    graph.add_conditional_edges(START, _start, ["research"])
    graph.add_edge("research", "judge")
    graph.add_conditional_edges("judge", _after_judge, ["extra", "write"])
    graph.add_edge("extra", "judge")
    graph.add_edge("write", END)
    return graph.compile(name="Research after approval")


GRAPH = build_graph()


async def research(run: Run, plan: Plan) -> Report:
    """Raises LimitReached only if the run was cancelled or the AI credit is gone."""
    run.budget.check_findings(len(plan.findings))
    state = await GRAPH.ainvoke({"plan": plan, "evidence": []}, context=run)
    return state["report"]
