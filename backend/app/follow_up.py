"""A question about a finished report: from its evidence if possible, else one small round."""

from app import prompts
from app.agents import CannotResearch, Draft, Run, ServiceDown, check_sentences, numbered
from app.budget import Step
from app.graph import research
from app.models import Request
from app.types import Finding, Plan, Report

WHO = "Follow-up agent"
NOT_ANSWERING = "The AI service is not answering. Please try again later."


async def answer_follow_up(run: Run, report: Report, question: str) -> Report:
    """The round is the normal graph with one finding, so it can't go round more often either."""
    answer = await run.ask(
        Step.RESEARCH,
        Request(
            model=run.settings.agent_model,
            instructions=prompts.FOLLOW_UP,
            text=_shown(run, report, question),
            answer_type=prompts.FollowUpAnswer,
            max_tokens=4000,
        ),
    )
    if answer is None:
        raise ServiceDown(NOT_ANSWERING)
    if answer.cannot_answer:
        raise CannotResearch(answer.cannot_answer)

    if answer.enough:
        plan = Plan(question=question, kind="open", findings=[])
        draft = Draft(answer=answer.answer, details={}, would_change="")
        checked = await check_sentences(run, plan, report.evidence, draft, Step.RESEARCH)
        if checked is None:
            raise ServiceDown(NOT_ANSWERING)
        if not checked.answer:  # a web search can't help with what is already in the report
            raise CannotResearch(
                "The report has evidence about this, but the answer didn't pass our check. "
                "Look at the evidence, or ask in another way."
            )
        run.trail.add(WHO, "Answered from the evidence of the report, without a new search")
        return Report(
            question=question,
            plan=plan,
            answer=checked.answer,
            details={},
            judgement=None,
            evidence=report.evidence,
        )

    finding = Finding(
        text=answer.statement or question,
        search_for=answer.search_for or question,
        search_against=answer.search_against or question,
    )
    run.trail.add(WHO, f"The report doesn't answer this, so one small round tests: {finding.text}")
    return await research(run, Plan(question=question, kind="open", findings=[finding]))


def _shown(run: Run, report: Report, question: str) -> str:
    verdicts = report.judgement.verdicts if report.judgement else []
    statements = "\n".join(
        f"- {report.plan.findings[verdict.finding].text} ({verdict.verdict.replace('_', ' ')})"
        for verdict in verdicts
    )
    return (
        f"Today is {run.today:%-d %B %Y}.\n\nFirst question: {report.question}\n\n"
        f"Verdicts:\n{statements}\n\n<evidence>\n"
        + "\n\n".join(numbered(report.evidence))
        + f"\n</evidence>\n\nNew question: {question}"
    )
