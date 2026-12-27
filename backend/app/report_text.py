"""The plan and the report as plain text for the terminal."""

import textwrap

from app.sources import site
from app.types import Plan, Report, Sentence

WIDTH = 96
VERDICTS = {
    "holds_up": "HOLDS UP",
    "mixed": "MIXED",
    "does_not_hold_up": "DOES NOT HOLD UP",
    "not_enough_evidence": "NOT ENOUGH EVIDENCE",
}


def _wrap(text: str, indent: str = "") -> str:
    return textwrap.fill(text, WIDTH, initial_indent=indent, subsequent_indent=indent)


def _with_sources(sentences: list[Sentence]) -> str:
    return " ".join(f"{s.text} [{', '.join(map(str, s.evidence))}]" for s in sentences)


def plan_text(plan: Plan) -> str:
    lines = ["", "PLAN", ""]
    for number, finding in enumerate(plan.findings, 1):
        lines += [
            _wrap(f"{number}. {finding.text}"),
            _wrap(f"for:     {finding.search_for}", "     "),
            _wrap(f"against: {finding.search_against}", "     "),
        ]
    if plan.left_out:
        lines += ["", "Left out:"]
        lines += [f"  {n}. {topic.topic}" for n, topic in enumerate(plan.left_out, 1)]
    return "\n".join(lines)


def report_text(report: Report) -> str:
    lines = ["", "=" * WIDTH, _wrap(report.question), "=" * WIDTH]
    for note in report.notes:
        lines += ["", _wrap(f"NOTE: {note}")]
    judgement = report.judgement
    if judgement and judgement.conclusion:
        lines += ["", _wrap(f"CONCLUSION: {judgement.conclusion}")]
        lines += [f"Confidence: {judgement.confidence}"]
    if report.answer:
        lines += ["", _wrap(_with_sources(report.answer))]
    if judgement:
        for verdict in judgement.verdicts:
            lines += [
                "",
                _wrap(f"{verdict.finding + 1}. {report.plan.findings[verdict.finding].text}"),
                f"   {VERDICTS[verdict.verdict]} ({verdict.confidence} confidence)",
                _wrap(verdict.reason, "   "),
            ]
            if report.details.get(verdict.finding):
                lines += ["", _wrap(_with_sources(report.details[verdict.finding]), "   ")]
    if report.would_change:
        lines += ["", _wrap(f"What would change this: {report.would_change}")]
    if report.plan.left_out:
        topics = "; ".join(topic.topic.rstrip(".") for topic in report.plan.left_out)
        lines += ["", _wrap(f"Not covered: {topics}")]
    lines += ["", "EVIDENCE"]
    for number, item in enumerate(report.evidence, 1):
        side = "for" if item.supports else "against"
        lines += [
            "",
            f"[{number}] {side} {item.finding + 1}, source score {item.score}/4, {site(item.url)}, "
            f"{item.published or 'no date'}",
            _wrap(f'"{" ".join(item.words.split())}"', "    "),
            f"    {item.url}",
        ]
    return "\n".join(lines)
