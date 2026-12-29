"""The whole flow with fake services."""

import asyncio
from decimal import Decimal

import pytest
from fakes import FACT, FakeModels, FakeSearch, judge_answer, make_run, plan, verdict

from app import prompts
from app.agents import CannotResearch, make_plan
from app.ai import OutOfCredit, TemporaryFailure
from app.budget import LimitReached, RunBudget, StopReason, TooManyFindings, Usage
from app.config import RunLimits
from app.graph import research
from app.report_text import report_text
from app.types import Page, Sentence

ACCEPTED = judge_answer(*(verdict(number, "holds_up") for number in (1, 2, 3)))
UNDECIDED = judge_answer(*(verdict(n, "not_enough_evidence", f"missing {n}") for n in (1, 2, 3)))
UNSURE = judge_answer(verdict(1), verdict(2, "not_enough_evidence", "missing year"))


def who_did_what(run) -> list[str]:
    return [step.who for step in run.trail.steps]


async def test_plan_never_has_more_than_three_findings():
    run = make_run()
    made = await make_plan(run, "What are the trends?")
    assert [f.text for f in made.findings] == ["Finding A", "Finding B", "Finding C"]
    assert [topic.topic for topic in made.left_out] == ["Children"]
    assert run.budget.usage.searches == 1
    assert run.budget.usage.ai_calls == 1


async def test_question_that_cannot_be_researched():
    answer = prompts.LeadAnswer(
        cannot_research="This is private.", is_choice=False, findings=[], left_out=[]
    )
    with pytest.raises(CannotResearch, match=r"This is private\."):
        await make_plan(make_run(FakeModels(LeadAnswer=answer)), "What did I eat?")


def test_swap_keeps_the_number_of_findings_and_can_be_undone():
    before = plan("A", "B")
    after = before.swap(1, 0)
    assert [f.text for f in after.findings] == ["Finding A", "Finding C"]
    assert after.left_out[0].topic == "Finding B"
    assert after.swap(1, 0).findings == before.findings


def test_plans_can_be_read_by_the_version_before_and_the_other_way_round():
    """That version had a skeptic, and a rollback brings it back."""
    saved = plan("A").model_dump(mode="json")
    assert saved["findings"][0]["search_against"] == saved["left_out"][0]["search_against"] == ""
    saved["findings"][0]["search_against"] = "against A"
    assert type(plan("A")).model_validate(saved) == plan("A")
    assert "search_against" not in str(prompts.LeadAnswer.model_json_schema())


async def test_full_run():
    run = make_run(FakeModels(JudgeAnswer=[UNDECIDED, ACCEPTED]))
    report = await research(run, plan("A", "B", "C"))

    assert run.engine.queries[:3] == ["for A", "for B", "for C"]
    assert sorted(run.engine.queries[3:]) == ["missing 1", "missing 2", "missing 3"]
    assert {(e.finding, e.supports) for e in report.evidence} == {
        (number, side) for number in range(3) for side in (True, False)
    }
    assert [s.text for s in report.answer] == ["Fraud leads."]
    assert [s.text for s in report.details[0]] == ["Fraud leads."]
    assert report.notes == []
    assert run.budget.usage.searches == 6
    assert run.budget.usage.ai_calls == 10  # 3 research, judge, 3 extra, judge, writer, check
    assert run.budget.usage.cost_usd == Decimal("0.010")


async def test_only_an_undecided_finding_gets_an_extra_search():
    judged = judge_answer(
        verdict(1, "holds_up"), verdict(2, "not_enough_evidence", "missing year"), verdict(3)
    )
    run = make_run(FakeModels(JudgeAnswer=judged))
    await research(run, plan("A", "B", "C"))
    assert run.engine.queries[:3] == ["for A", "for B", "for C"]
    assert sorted(run.engine.queries[3:]) == ["missing year"]
    assert len(run.models.asked(prompts.JudgeAnswer)) == 2


async def test_the_second_judging_decides():
    after = judge_answer(verdict(1, "does_not_hold_up"), verdict(2, "holds_up"))
    run = make_run(FakeModels(JudgeAnswer=[UNDECIDED, after]))
    report = await research(run, plan("A", "B"))
    assert [v.verdict for v in report.judgement.verdicts] == ["does_not_hold_up", "holds_up"]
    assert report.notes == []


@pytest.mark.parametrize(
    "judged", [ACCEPTED, judge_answer(verdict(1), verdict(2, "not_enough_evidence"))]
)
async def test_no_second_look_when_the_judge_asks_for_nothing(judged):
    run = make_run(FakeModels(JudgeAnswer=judged))
    await research(run, plan("A", "B"))
    assert run.engine.queries == ["for A", "for B"]
    assert len(run.models.asked(prompts.JudgeAnswer)) == 1
    assert run.budget.usage.second_looks == 0


async def test_if_the_second_judging_fails_the_first_verdicts_stay_and_the_report_says_so():
    judged = [UNSURE, TemporaryFailure("busy")]
    run = make_run(FakeModels(JudgeAnswer=judged))
    report = await research(run, plan("A", "B"))
    assert [v.verdict for v in report.judgement.verdicts] == ["mixed", "not_enough_evidence"]
    assert "verdicts rest on the first round" in report.notes[0]
    assert report.answer


@pytest.mark.parametrize("judged", [UNDECIDED, UNSURE])
async def test_never_a_third_look(judged):
    run = make_run(FakeModels(JudgeAnswer=judged))
    await research(run, plan("A", "B"))
    assert len(run.models.asked(prompts.JudgeAnswer)) == 2
    assert run.budget.usage.second_looks == 1
    assert len(run.engine.queries) == len(set(run.engine.queries))


async def test_a_retry_uses_up_a_search_of_the_second_look_and_the_report_says_so():
    class Flaky(FakeSearch):
        async def search(self, query: str) -> list[Page]:
            pages = await super().search(query)
            if query == "for A" and self.queries.count(query) < 3:
                raise TemporaryFailure
            return pages

    run = make_run(FakeModels(JudgeAnswer=UNDECIDED), engine=Flaky())
    run.budget = RunBudget(RunLimits(), Usage(searches=1))
    report = await research(run, plan("A", "B", "C"))
    assert run.budget.usage.searches == 7
    assert sum(query.startswith("missing") for query in run.engine.queries) == 1
    assert "the limit for web searches" in report.notes[-1]
    assert report.answer


async def test_unsure_judge_gets_one_extra_search():
    run = make_run(FakeModels(JudgeAnswer=UNSURE))
    report = await research(run, plan("A", "B"))
    assert run.engine.queries.count("missing year") == 1
    assert len(run.models.asked(prompts.JudgeAnswer)) == 2
    assert report.judgement.verdicts[1].verdict == "not_enough_evidence"
    assert report.answer


async def test_no_second_judging_when_the_extra_search_finds_nothing():
    class EmptyExtra(FakeModels):
        def ReaderAnswer(self, request):
            if request.instructions == prompts.EXTRA:
                return prompts.ReaderAnswer(passages=[])
            return super().ReaderAnswer(request)

    run = make_run(EmptyExtra(JudgeAnswer=UNSURE))
    assert (await research(run, plan("A", "B"))).answer
    assert len(run.models.asked(prompts.JudgeAnswer)) == 1


async def test_made_up_quotes_are_thrown_away():
    made_up = prompts.Passage(
        page=1, quote="Fraud made up 99 percent of all", table_heading="", point="", supports=1
    )
    no_page = prompts.Passage(page=7, quote=FACT, table_heading="", point="", supports=True)
    answer = prompts.ReaderAnswer(passages=[made_up, no_page])
    run = make_run(FakeModels(ReaderAnswer=answer))
    report = await research(run, plan("A", "B"))
    assert report.evidence == []
    assert "No usable evidence" in report.notes[0]
    assert run.models.asked(prompts.JudgeAnswer) == []
    rejected = [item for step in run.trail.steps for item in step.details.get("rejected", [])]
    assert {item["reason"] for item in rejected} == {
        "not on the page",
        "names a page that doesn't exist",
    }


class TablePages(FakeSearch):
    async def search(self, query):
        rows = "|2025|294|2,03,897|\n|2026- up to 27.07.2026|100|1,51,526|"
        table = f"|Year|Potholes|Distraction|\n{rows}"
        return [Page(url="https://data.gov.in/x", title=f"Report {query}", text=table)]


@pytest.mark.parametrize(
    ("heading", "kept"), [("|Year|Potholes|Distraction|", True), ("|Year|Deaths|", False)]
)
async def test_a_table_row_carries_its_heading_if_it_is_real(heading, kept):
    row = prompts.Passage(
        page=1,
        quote="|2026- up to 27.07.2026|100|1,51,526|",
        table_heading=heading,
        point="",
        supports=True,
    )
    models = FakeModels(ReaderAnswer=prompts.ReaderAnswer(passages=[row]))
    run = make_run(models, engine=TablePages())
    report = await research(run, plan("A", "B"))
    assert report.evidence[0].table_heading == (heading if kept else "")
    for answer_type in (prompts.JudgeAnswer, prompts.WriterAnswer, prompts.CheckerAnswer):
        assert (heading in models.asked(answer_type)[-1].text) is kept
    rejected = [item for step in run.trail.steps for item in step.details.get("rejected", [])]
    assert bool(rejected) is not kept


async def test_same_quote_on_two_sites_counts_once():
    copied = prompts.Passage(page=1, quote=FACT, table_heading="", point="Shows it", supports=True)
    run = make_run(FakeModels(ReaderAnswer=prompts.ReaderAnswer(passages=[copied])))
    report = await research(run, plan("A", "B"))
    assert [item.finding for item in report.evidence] == [0, 1]


async def test_verdict_without_evidence_on_that_side_is_not_accepted():
    judged = judge_answer(verdict(1, "does_not_hold_up"), verdict(2, "holds_up"))
    run = make_run(FakeModels(JudgeAnswer=judged))
    report = await research(run, plan("A", "B"))
    assert [v.verdict for v in report.judgement.verdicts] == ["not_enough_evidence", "holds_up"]


async def test_the_judge_cannot_bring_in_figures_of_its_own():
    judged = judge_answer(verdict(1), verdict(2))
    judged.conclusion = "Fraud is 80 percent of it."
    judged.verdicts[0].reason = "It rose by 12 percent [1]."
    judged.verdicts[1].reason = "Two sources agree [1, 2]."
    report = await research(make_run(FakeModels(JudgeAnswer=judged)), plan("A", "B"))
    assert report.judgement.conclusion == ""
    assert [v.reason for v in report.judgement.verdicts] == ["", "Two sources agree [1, 2]."]


async def test_the_judge_cannot_name_evidence_that_does_not_exist():
    judged = judge_answer(verdict(1), verdict(2))
    judged.verdicts[0].reason = "Two sources agree [1, 9]."
    report = await research(make_run(FakeModels(JudgeAnswer=judged)), plan("A", "B"))
    assert report.judgement.verdicts[0].reason == ""


async def test_unsupported_sentences_are_removed_with_the_reason():
    written = prompts.WriterAnswer(
        answer=[
            Sentence(text="Fine.", evidence=[1]),
            Sentence(text="Too strong.", evidence=[1]),
            Sentence(text="Forgotten by the checker.", evidence=[1]),
            Sentence(text="No source.", evidence=[]),
            Sentence(text="Wrong source.", evidence=[1, 99]),
            Sentence(text="It was 40 percent.", evidence=[1]),
            Sentence(text="Evidence [1] is the strongest.", evidence=[1]),
            Sentence(text="Evidence [2] is the strongest.", evidence=[1]),
        ],
        findings=[],
        would_change="If it passes 77 percent.",
    )
    checked = prompts.CheckerAnswer(
        results=[
            prompts.SentenceResult(sentence=1, supported=True, reason=""),
            prompts.SentenceResult(sentence=2, supported=False, reason="too certain"),
            prompts.SentenceResult(sentence=4, supported=True, reason=""),
        ]
    )
    run = make_run(FakeModels(WriterAnswer=written, CheckerAnswer=checked))
    report = await research(run, plan("A", "B"))
    assert [s.text for s in report.answer] == ["Fine.", "Evidence [1] is the strongest."]
    assert report.would_change == ""
    removed = run.trail.steps[-1].details["removed"]
    assert {item["sentence"]: item["reason"] for item in removed} == {
        "Too strong.": "too certain",
        "Forgotten by the checker.": "was not checked",
        "No source.": "no evidence given",
        "Wrong source.": "no evidence given",
        "It was 40 percent.": "number not in its evidence: 40",
        "Evidence [2] is the strongest.": "number not in its evidence: 2",
    }


@pytest.mark.parametrize(
    ("broken", "note"),
    [
        ("JudgeAnswer", "The judge could not finish"),
        ("WriterAnswer", "The written part could not be finished"),
        ("CheckerAnswer", "The written part could not be finished"),
    ],
)
async def test_a_step_that_keeps_failing_is_reported_and_nothing_unchecked_is_shown(broken, note):
    run = make_run(FakeModels(**{broken: TemporaryFailure("busy")}))
    report = await research(run, plan("A", "B"))
    assert report.answer == []
    assert report.evidence
    assert note in report.notes[0]
    assert (report.judgement is None) == (broken == "JudgeAnswer")


async def test_one_failing_search_does_not_end_the_run():
    class Flaky(FakeSearch):
        async def search(self, query: str) -> list[Page]:
            pages = await super().search(query)
            if query == "missing 1":
                raise TemporaryFailure
            return pages

    run = make_run(FakeModels(JudgeAnswer=UNDECIDED), engine=Flaky())
    report = await research(run, plan("A", "B"))
    assert run.engine.queries.count("missing 1") == 3
    assert len(report.evidence) == 3
    assert report.answer


async def test_no_search_credit_still_gives_a_report():
    class Empty(FakeSearch):
        async def search(self, query: str) -> list[Page]:
            if query.startswith("missing"):
                raise OutOfCredit
            return await super().search(query)

    report = await research(
        make_run(FakeModels(JudgeAnswer=UNDECIDED), engine=Empty()), plan("A", "B")
    )
    assert report.answer
    assert "end of this month's web searches" in report.notes[-1]


async def test_no_ai_credit_ends_the_run():
    run = make_run(FakeModels(ReaderAnswer=OutOfCredit("OpenAI")))
    with pytest.raises(LimitReached) as stop:
        await research(run, plan("A", "B"))
    assert stop.value.reason == StopReason.NO_AI_CREDIT
    assert run.models.asked(prompts.JudgeAnswer) == []


async def test_cancel_ends_a_waiting_run_at_once():
    class Slow(FakeSearch):
        async def search(self, query: str) -> list[Page]:
            await asyncio.sleep(60)
            return []

    run = make_run(engine=Slow())
    task = asyncio.create_task(research(run, plan("A", "B")))
    await asyncio.sleep(0.05)
    run.budget.stop(StopReason.CANCELLED)
    async with asyncio.timeout(2):
        with pytest.raises(LimitReached):
            await task


async def test_a_search_that_hangs_cannot_use_the_time_of_the_judge_and_writer():
    class Slow(FakeSearch):
        async def search(self, query: str) -> list[Page]:
            if query.startswith("missing"):
                await asyncio.sleep(60)
            return await super().search(query)

    limits = RunLimits(max_seconds=3, reserved_seconds=0.9)
    run = make_run(FakeModels(JudgeAnswer=UNDECIDED), engine=Slow(), limits=limits)
    async with asyncio.timeout(3):
        report = await research(run, plan("A", "B"))
    assert report.answer
    assert "the time limit" in report.notes[-1]


async def test_every_call_failing_stays_inside_the_call_limit():
    run = make_run(FakeModels(ReaderAnswer=TemporaryFailure("busy", Decimal(0))))
    await research(run, plan("A", "B", "C"))
    assert run.budget.usage.ai_calls <= 16


async def test_a_plan_with_too_many_findings_costs_nothing():
    run = make_run()
    with pytest.raises(TooManyFindings):
        await research(run, plan("A", "B", "C", "D"))
    assert run.engine.queries == []


async def test_text_of_a_long_page_is_cut_for_the_agent():
    class Long(FakeSearch):
        async def search(self, query: str) -> list[Page]:
            page = (await super().search(query))[0]
            return [page.model_copy(update={"text": page.text + "x" * 90_000})]

    run = make_run(engine=Long())
    await research(run, plan("A", "B"))
    assert max(len(request.text) for request in run.models.requests) < 10_000


async def test_report_as_text():
    text = report_text(await research(make_run(), plan("A", "B")))
    for part in ("CONCLUSION: Fraud leads.", "MIXED (high confidence)", "Not covered: Children"):
        assert part in text
