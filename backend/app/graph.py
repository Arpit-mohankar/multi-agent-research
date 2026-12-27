"""The order of the work after the plan is approved, as a LangGraph graph.

research (one per finding) -> judge -> second look, once at most -> judge -> write -> end

The second look is a skeptic for each finding that holds up, and an extra search for each one the
judge could not decide.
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
    concerns: Annotated[dict[int, str], lambda old, new: old | new]
    judgement: Judgement | None
    judged: int  # how much evidence the last judgement was based on
    second_judging_failed: bool
    report: Report


class ForFinding(TypedDict):
    plan: Plan
    number: int
    evidence: list[Evidence]  # what the skeptic has to beat
    missing: str  # what the extra search looks for


async def _gather(run: Run, who: str, instructions: str, task: ForFinding, query: str, extra=""):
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
        return [], ""


def _start(state: State) -> list[Send]:
    plan = state["plan"]
    return [
        Send("research", ForFinding(plan=plan, number=number, evidence=[], missing=""))
        for number in range(len(plan.findings))
    ]


async def _research(task: ForFinding, runtime: Runtime[Run]) -> dict[str, Any]:
    number = task["number"]
    evidence, _ = await _gather(
        runtime.context,
        f"Research agent {number + 1}",
        prompts.RESEARCHER,
        task,
        task["plan"].findings[number].search_for,
    )
    return {"evidence": evidence}


async def _skeptic(task: ForFinding, runtime: Runtime[Run]) -> dict[str, Any]:
    number = task["number"]
    so_far = "\n".join(f"- {item.words} ({item.title})" for item in task["evidence"])
    evidence, concern = await _gather(
        runtime.context,
        f"Skeptic agent {number + 1}",
        prompts.SKEPTIC,
        task,
        task["plan"].findings[number].search_against,
        f"<evidence_found_so_far>\n{so_far}\n</evidence_found_so_far>\n\n",
    )
    return {"evidence": evidence, "concerns": {number: concern}}


async def _extra(task: ForFinding, runtime: Runtime[Run]) -> dict[str, Any]:
    evidence, _ = await _gather(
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
        judgement = await agents.judge(run, state["plan"], evidence, state.get("concerns", {}))
    except LimitReached:
        if run.budget.stopped:
            raise
        judgement = None
    if judgement is None and first:
        return {"second_judging_failed": True}
    return {"judgement": judgement, "judged": len(evidence)}


def _after_judge(state: State, runtime: Runtime[Run]) -> list[Send] | str:
    """The one second look: test what is about to be accepted, fill the gap where it was unsure."""
    judgement = state.get("judgement")
    tasks = []
    for verdict in judgement.verdicts if judgement else []:
        if verdict.verdict == "holds_up":
            agent = "skeptic"
        elif verdict.verdict == "not_enough_evidence" and verdict.missing.strip():
            agent = "extra"
        else:
            continue
        evidence = [item for item in state["evidence"] if item.finding == verdict.finding]
        task = ForFinding(
            plan=state["plan"],
            number=verdict.finding,
            evidence=evidence,
            missing=verdict.missing,
        )
        tasks.append(Send(agent, task))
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
    graph.add_node("skeptic", _skeptic)
    graph.add_node("judge", _judge)
    graph.add_node("extra", _extra)
    graph.add_node("write", _write)
    graph.add_conditional_edges(START, _start, ["research"])
    graph.add_edge("research", "judge")
    graph.add_conditional_edges("judge", _after_judge, ["skeptic", "extra", "write"])
    graph.add_edge("skeptic", "judge")
    graph.add_edge("extra", "judge")
    graph.add_edge("write", END)
    return graph.compile(name="Research after approval")


GRAPH = build_graph()


async def research(run: Run, plan: Plan) -> Report:
    """Raises LimitReached only if the run was cancelled or the AI credit is gone."""
    run.budget.check_findings(len(plan.findings))
    state = await GRAPH.ainvoke({"plan": plan, "evidence": [], "concerns": {}}, context=run)
    return state["report"]
