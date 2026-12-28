"""Asking, approving, cancelling and reading back, through the real API and a real database."""

import asyncio
from decimal import Decimal

import pytest
from alembic import command
from fakes import FakeModels, FakeSearch
from website import (
    QUESTION,
    ask,
    events_of,
    finished,
    followed_up,
    open_site,
    planned,
    show,
    wait_for,
)

from app import prompts
from app.ai import OutOfCredit, TemporaryFailure
from app.types import Page


class Gate(FakeSearch):
    """Searches that start with `word` wait until the gate is opened."""

    def __init__(self, word: str) -> None:
        super().__init__()
        self.word = word
        self.opened = asyncio.Event()

    async def search(self, query: str) -> list[Page]:
        pages = await super().search(query)
        if query.startswith(self.word):
            await self.opened.wait()
        return pages


def test_the_migrations_make_exactly_our_tables(alembic_config, empty_database):
    command.check(alembic_config)


async def test_a_question_from_start_to_finish(database_url):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        question_id = await planned(user)
        waiting = await show(user, question_id)
        assert [f["text"] for f in waiting["plan"]["findings"]] == [
            "Finding A",
            "Finding B",
            "Finding C",
        ]
        assert waiting["report"] is None
        assert waiting["used"]["searches"] == 1

        assert (await user.post(f"/api/questions/{question_id}/approve")).status_code == 200
        done = await wait_for(user, question_id, "done")
        assert done["report"]["answer"][0]["text"] == "Fraud leads."
        assert done["report"]["details"]["0"][0]["text"] == "Fraud leads."
        assert done["used"]["searches"] == 4  # planning included
        assert done["used"]["ai_calls"] == 7
        assert Decimal(done["used"]["cost_usd"]) == Decimal("0.007")

        steps = (await user.get(f"/api/questions/{question_id}/steps")).json()
        who = [step["who"] for step in steps]
        assert who[0] == "Lead agent"
        assert who[-1] == "Sentence check"
        assert "Judge" in who
        assert [step["seconds"] for step in steps] == sorted(step["seconds"] for step in steps)
        assert any(step["details"].get("kept") for step in steps)

        history = (await user.get("/api/questions")).json()
        assert [(row["text"], row["status"]) for row in history] == [(QUESTION, "done")]
        assert (await user.get("/api/me")).json()["questions_left"] == 2


async def test_nobody_else_can_see_or_touch_a_question(database_url):
    async with open_site(database_url) as site:
        question_id = await planned(await site.visitor("asha"))
        url = f"/api/questions/{question_id}"
        requests = [
            ("GET", url, None),
            ("GET", f"{url}/steps", None),
            ("GET", f"{url}/events", None),
            ("POST", f"{url}/approve", None),
            ("POST", f"{url}/cancel", None),
            ("PUT", f"{url}/share", {"shared": True}),
            ("POST", f"{url}/follow-ups", {"text": "And now?"}),
            ("POST", "/api/questions", {"text": QUESTION, "parent_id": question_id}),
        ]
        for name, status in (("ravi", 404), ("", 401)):
            other = await site.visitor(name)
            for method, address, body in requests:
                response = await other.request(method, address, json=body)
                assert response.status_code == status, (name, method, address)
        assert (await (await site.visitor("ravi")).get("/api/questions")).json() == []
        assert (await (await site.visitor()).get("/api/questions")).status_code == 401
        assert await site.sql("select status from questions") == [("waiting",)]


async def test_a_double_click_on_approve_starts_one_run(database_url):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        question_id = await planned(user)
        url = f"/api/questions/{question_id}/approve"
        clicks = await asyncio.gather(*(user.post(url) for _ in range(5)))
        assert {click.status_code for click in clicks} == {200}
        done = await wait_for(user, question_id, "done")
        assert done["used"]["ai_calls"] == 7
        judged = await site.sql("select count(*) from steps where text like 'Wrote%'")
        assert judged == [(1,)]
        assert (await user.post(url)).json()["status"] == "done"


async def test_a_double_click_on_ask_starts_one_question(database_url):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        body = {"text": QUESTION}
        clicks = await asyncio.gather(*(user.post("/api/questions", json=body) for _ in range(5)))
        assert sorted(click.status_code for click in clicks) == [201, 409, 409, 409, 409]
        assert await site.sql("select count(*) from questions") == [(1,)]


async def test_the_edited_plan_is_the_one_that_runs(database_url):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        question_id = await planned(user)
        mine = {"text": "My finding", "search_for": "mine for", "search_against": "mine against"}
        url = f"/api/questions/{question_id}/approve"
        for wrong in ([mine] * 4, [], [{**mine, "text": " "}], [{**mine, "text": "x" * 601}]):
            assert (await user.post(url, json={"findings": wrong})).status_code == 422
        assert (await user.post(url, json={"findings": [mine]})).status_code == 200
        done = await wait_for(user, question_id, "done")
        assert [finding["text"] for finding in done["plan"]["findings"]] == ["My finding"]
        assert done["report"]["plan"]["question"] == QUESTION
        searched = await site.sql("select details->>'query' from steps where details ? 'query'")
        assert ("mine for",) in searched
        assert ("for A",) not in searched


@pytest.mark.parametrize("text", ["", "too short", "x" * 501, " " * 50])
async def test_a_question_that_is_too_short_or_long_costs_nothing(database_url, text):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        assert (await user.post("/api/questions", json={"text": text})).status_code == 422
        assert await site.sql("select count(*) from questions") == [(0,)]


async def test_cancel_before_the_approval(database_url):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        question_id = await planned(user)
        assert (await user.post(f"/api/questions/{question_id}/cancel")).status_code == 204
        assert (await show(user, question_id))["status"] == "cancelled"
        late = await user.post(f"/api/questions/{question_id}/approve")
        assert (late.status_code, late.json()["code"]) == (409, "not_waiting")


@pytest.mark.parametrize("word", ["What are", "for"])
async def test_cancel_stops_a_question_that_is_working(database_url, word):
    async with open_site(database_url, engine=Gate(word)) as site:
        user = await site.visitor("asha")
        if word == "for":
            question_id = await planned(user)
            await user.post(f"/api/questions/{question_id}/approve")
        else:
            question_id = await ask(user)
        await asyncio.sleep(0.05)
        await user.post(f"/api/questions/{question_id}/cancel")
        stopped = await wait_for(user, question_id, "cancelled")
        assert stopped["report"] is None
        assert (await user.post("/api/questions", json={"text": QUESTION})).status_code == 201


async def test_a_plan_expires(database_url):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        question_id = await planned(user)
        await site.sql("update questions set planned_at = now() - interval '23 hours'")
        assert (await show(user, question_id))["status"] == "waiting"
        await site.sql("update questions set planned_at = now() - interval '25 hours'")
        late = await user.post(f"/api/questions/{question_id}/approve")
        assert late.status_code == 409
        assert (await show(user, question_id))["status"] == "expired"
        assert len(await site.sql("select 1 from steps where who = 'Judge'")) == 0


async def test_live_events_show_every_step_once_and_can_continue(database_url):
    gate = Gate("for B")
    async with open_site(database_url, engine=gate) as site:
        user = await site.visitor("asha")
        question_id = await planned(user)
        await user.post(f"/api/questions/{question_id}/approve")
        watching = asyncio.create_task(events_of(user, question_id))
        await asyncio.sleep(0.1)
        gate.opened.set()
        events = await watching
        saved = (await user.get(f"/api/questions/{question_id}/steps")).json()
        assert [event["data"] for event in events[:-1]] == saved
        assert events[-1]["event"] == "end"
        assert events[-1]["data"] == {"status": "done"}

        third = events[2]["id"]
        rest = await events_of(user, question_id, **{"Last-Event-ID": third})
        assert rest == events[3:]


async def test_a_question_that_cannot_be_researched_says_why_and_counts(database_url):
    refused = prompts.LeadAnswer(
        cannot_research="This is private.", is_choice=False, findings=[], left_out=[]
    )
    async with open_site(database_url, FakeModels(LeadAnswer=refused)) as site:
        user = await site.visitor("asha")
        question = await wait_for(user, await ask(user), "refused")
        assert question["problem"] == "This is private."
        assert (await user.get("/api/me")).json()["questions_left"] == 2


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        (TemporaryFailure("busy"), "AI service is not answering"),
        (OutOfCredit("OpenAI"), "no AI credit left"),
        (RuntimeError("a bug"), "Something went wrong on our side"),
    ],
)
async def test_our_own_failure_does_not_use_up_a_question(database_url, answer, problem):
    async with open_site(database_url, FakeModels(LeadAnswer=answer)) as site:
        user = await site.visitor("asha")
        question = await wait_for(user, await ask(user), "failed")
        assert problem in question["problem"]
        assert "a bug" not in question["problem"]
        assert (await user.get("/api/me")).json()["questions_left"] == 3


async def test_a_restart_marks_what_was_running_as_failed_and_starts_nothing(database_url):
    async with open_site(database_url, engine=Gate("for")) as site:
        user = await site.visitor("asha")
        question_id = await planned(user)
        await user.post(f"/api/questions/{question_id}/approve")
        await asyncio.sleep(0.05)
    assert not [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        question = await show(user, question_id)
        assert question["status"] == "failed"
        assert "restarted" in question["problem"]
        assert question["used"]["searches"] >= 1


async def test_after_a_crash_what_was_running_is_failed_and_what_it_spent_still_counts(
    database_url,
):
    async with open_site(database_url) as site:
        user_id = await site.add_user("asha")
        for status in ("planning", "running", "waiting", "done"):
            await add_question(site, user_id, status=status, cost="0.01")
    async with open_site(database_url) as site:
        rows = await site.sql("select status, cost_usd from questions order by status")
        cost = Decimal("0.01")
        assert rows == [("done", cost), ("failed", cost), ("failed", cost), ("waiting", cost)]


async def add_question(site, user_id: int, status="done", cost="0", hours_ago=2, started="now()"):
    await site.sql(
        "insert into questions (id, user_id, text, status, problem, searches, ai_calls,"
        " second_looks, seconds, cost_usd, created_at, started_at, planned_at)"
        " values (gen_random_uuid(), :user_id, 'Old question', :status, '', 0, 0, 0, 0, :cost,"
        f" now() - make_interval(hours => :hours_ago), {started}, now())",
        user_id=user_id,
        status=status,
        cost=Decimal(cost),
        hours_ago=hours_ago,
    )


async def refused_with(client) -> str:
    response = await client.post("/api/questions", json={"text": QUESTION})
    assert response.status_code == 429, response.text
    return response.json()["code"]


@pytest.mark.parametrize("two_that_count", [("done", "cancelled"), ("expired", "refused")])
async def test_three_questions_a_user_and_cancelled_ones_count(database_url, two_that_count):
    async with open_site(database_url) as site:
        user, user_id = await site.visitor("asha"), await site.add_user("asha")
        for status in (*two_that_count, "failed"):
            await add_question(site, user_id, status=status)
        assert (await user.get("/api/me")).json()["questions_left"] == 1
        await planned(user)
        assert await refused_with(user) == "user_limit"
        await planned(await site.visitor("ravi"))


async def test_ten_questions_an_hour_for_the_whole_site(database_url):
    async with open_site(database_url) as site:
        for number in range(9):
            await add_question(site, await site.add_user(f"user {number}"), "failed", hours_ago=0)
        await add_question(site, await site.add_user("earlier"))
        visitors = [await site.visitor(name) for name in ("asha", "ravi", "meena")]
        body = {"text": QUESTION}
        asked = await asyncio.gather(*(v.post("/api/questions", json=body) for v in visitors))
        assert sorted(response.status_code for response in asked) == [201, 429, 429]


@pytest.mark.parametrize("table", ["question", "follow-up"])
async def test_one_dollar_a_day_and_running_work_counts_in_full(database_url, table):
    async with open_site(database_url) as site:
        user, other = await site.visitor("asha"), await site.add_user("other")
        question_id = await finished(user)
        waiting = await planned(user)
        yesterday = "now() - interval '25 hours'"
        await add_question(site, other, cost="5", started=yesterday)
        await add_question(site, other, cost="0.90" if table == "question" else "0.88")
        await add_question(site, other, status="running")
        # With 0.05 for each running one and the 0.008 asha used, a cent too little is left.
        if table == "question":
            assert await refused_with(user) == "daily_cost"
            response = await user.post(f"/api/questions/{waiting}/approve")
        else:
            await add_question(site, other, status="running")
            url = f"/api/questions/{question_id}/follow-ups"
            response = await user.post(url, json={"text": "And now?"})
        assert (response.status_code, response.json()["code"]) == (429, "daily_cost")


async def test_what_was_spent_yesterday_does_not_count_today(database_url):
    async with open_site(database_url) as site:
        other = await site.add_user("other")
        await add_question(site, other, cost="5", started="now() - interval '25 hours'")
        await planned(await site.visitor("asha"))


async def test_what_is_spent_is_saved_while_the_question_runs(database_url):
    gate = Gate("for B")
    async with open_site(database_url, engine=gate) as site:
        user = await site.visitor("asha")
        question_id = await planned(user)
        await user.post(f"/api/questions/{question_id}/approve")
        await asyncio.sleep(0.1)
        question = await show(user, question_id)
        assert question["status"] == "running"
        assert question["used"]["searches"] == 4
        gate.opened.set()
        await wait_for(user, question_id, "done")


NOT_ENOUGH = prompts.FollowUpAnswer(
    cannot_answer="",
    enough=False,
    answer=[],
    statement="Kerala had the most cases in 2023.",
    search_for="Kerala for",
    search_against="Kerala against",
)


async def test_a_follow_up_is_answered_from_the_report_without_a_search(database_url):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        question_id = await finished(user)
        follow_up = await followed_up(user, question_id)
        assert follow_up["status"] == "done"
        assert follow_up["report"]["answer"][0]["text"] == "Fraud leads."
        assert follow_up["report"]["evidence"]
        assert follow_up["used"]["searches"] == 0
        assert follow_up["used"]["ai_calls"] == 2
        steps = (await user.get(f"/api/questions/{question_id}/steps")).json()
        assert [s["who"] for s in steps if s["follow_up_id"] == follow_up["id"]] == [
            "Sentence check",
            "Follow-up agent",
        ]
        question = await show(user, question_id)
        assert question["used"]["ai_calls"] == 7  # its own numbers stay as they were
        assert question["follow_ups_left"] == 4


async def test_a_follow_up_does_one_small_round_at_most(database_url):
    accepted = prompts.JudgeVerdict(
        statement=1, verdict="holds_up", confidence="high", reason="Because.", missing=""
    )
    judged = prompts.JudgeAnswer(
        verdicts=[accepted], candidates=[], conclusion="Kerala leads.", confidence="high"
    )
    engine = FakeSearch()
    models = FakeModels(JudgeAnswer=judged, FollowUpAnswer=NOT_ENOUGH)
    async with open_site(database_url, models, engine) as site:
        user = await site.visitor("asha")
        question_id = await finished(user)
        before = len(engine.queries)
        follow_up = await followed_up(user, question_id)
        assert follow_up["status"] == "done"
        assert follow_up["report"]["judgement"]["conclusion"] == "Kerala leads."
        assert engine.queries[before:] == ["Kerala for", "Kerala against"]
        assert follow_up["used"]["searches"] == 2
        assert follow_up["used"]["ai_calls"] == 7


@pytest.mark.parametrize(
    ("check", "status", "problem"),
    [
        (prompts.CheckerAnswer(results=[]), "refused", "didn't pass our check"),
        (TemporaryFailure("busy"), "failed", "not answering"),
    ],
)
async def test_an_unchecked_answer_is_never_shown_and_never_searched_for(
    database_url, check, status, problem
):
    models, engine = FakeModels(), FakeSearch()
    async with open_site(database_url, models, engine) as site:
        user = await site.visitor("asha")
        question_id = await finished(user)
        models.answers["CheckerAnswer"] = check
        before = len(engine.queries)
        follow_up = await followed_up(user, question_id)
        assert follow_up["status"] == status
        assert problem in follow_up["problem"]
        assert follow_up["report"] is None
        assert len(engine.queries) == before


async def test_a_follow_up_stops_at_its_own_limit_and_says_so(database_url):
    class Broken(FakeSearch):
        async def search(self, query: str) -> list[Page]:
            pages = await super().search(query)
            if query.startswith("Kerala"):
                raise TemporaryFailure
            return pages

    engine = Broken()
    async with open_site(database_url, FakeModels(FollowUpAnswer=NOT_ENOUGH), engine) as site:
        user = await site.visitor("asha")
        follow_up = await followed_up(user, await finished(user), "Which state had the most cases?")
        assert follow_up["used"]["searches"] == engine.queries.count("Kerala for") == 2
        assert "No usable evidence" in follow_up["report"]["notes"][0]


async def test_five_follow_ups_a_report_and_one_at_a_time(database_url):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        waiting = await planned(user)
        url = f"/api/questions/{waiting}/follow-ups"
        early = await user.post(url, json={"text": "And now?"})
        assert (early.status_code, early.json()["code"]) == (409, "not_done")
        question_id = await finished(user)
        url = f"/api/questions/{question_id}/follow-ups"
        clicks = await asyncio.gather(*(user.post(url, json={"text": "Why?"}) for _ in range(3)))
        assert sorted(click.status_code for click in clicks) == [201, 409, 409]
        await events_of(user, question_id)  # ends when the follow-up is finished
        for _ in range(4):
            await followed_up(user, question_id)
        sixth = await user.post(url, json={"text": "Why?"})
        assert (sixth.status_code, sixth.json()["code"]) == (429, "follow_up_limit")


async def test_a_follow_up_can_be_cancelled(database_url):
    engine = Gate("Kerala")
    async with open_site(database_url, FakeModels(FollowUpAnswer=NOT_ENOUGH), engine) as site:
        user = await site.visitor("asha")
        question_id = await finished(user)
        url = f"/api/questions/{question_id}"
        await user.post(f"{url}/follow-ups", json={"text": "Which state?"})
        await asyncio.sleep(0.05)
        assert (await user.post("/api/questions", json={"text": QUESTION})).status_code == 409
        await user.post(f"{url}/cancel")
        assert (await events_of(user, question_id))[-1]["data"] == {"status": "done"}
        question = await show(user, question_id)
        assert [row["status"] for row in question["follow_ups"]] == ["cancelled"]


async def test_a_follow_up_about_something_else_is_refused(database_url):
    other = NOT_ENOUGH.model_copy(update={"cannot_answer": "This isn't about the report."})
    async with open_site(database_url, FakeModels(FollowUpAnswer=other)) as site:
        user = await site.visitor("asha")
        follow_up = await followed_up(user, await finished(user))
        assert (follow_up["status"], follow_up["problem"]) == (
            "refused",
            "This isn't about the report.",
        )


async def test_dig_deeper_is_a_new_question_that_knows_the_first(database_url):
    models = FakeModels()
    async with open_site(database_url, models) as site:
        user = await site.visitor("asha")
        first = await finished(user)
        second = await planned(user, question="How are children affected?", parent_id=first)
        assert (await show(user, second))["parent_id"] == first
        asked = models.asked(prompts.LeadAnswer)
        assert "deeper" not in asked[0].text
        assert QUESTION in asked[1].text
        assert (await user.get("/api/me")).json()["questions_left"] == 1


async def test_a_shared_report_can_be_read_by_anyone_until_it_is_unshared(database_url):
    async with open_site(database_url) as site:
        user, stranger = await site.visitor("asha"), await site.visitor()
        question_id = await finished(user)
        await followed_up(user, question_id, "My private question?")
        addresses = [f"/api/shared/{question_id}", f"/api/shared/{question_id}/steps"]
        for address in addresses:
            assert (await stranger.get(address)).status_code == 404

        url = f"/api/questions/{question_id}/share"
        assert (await user.put(url, json={"shared": True})).status_code == 204
        assert (await show(user, question_id))["is_shared"]
        report, steps = [await stranger.get(address) for address in addresses]
        assert report.json()["report"]["answer"][0]["text"] == "Fraud leads."
        assert steps.json()[-1]["who"] == "Sentence check"
        for answer in (report, steps):
            assert "private" not in answer.text
            assert "asha" not in answer.text
        assert (await stranger.get(f"/api/questions/{question_id}")).status_code == 401

        await user.put(url, json={"shared": False})
        for address in addresses:
            assert (await stranger.get(address)).status_code == 404


async def test_only_a_finished_report_can_be_shared(database_url):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        url = f"/api/questions/{await planned(user)}/share"
        assert (await user.put(url, json={"shared": True})).status_code == 409


async def test_examples_are_shown_only_while_they_are_shared(database_url):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        first, second = await finished(user), await finished(user)
        await user.put(f"/api/questions/{first}/share", json={"shared": True})
    async with open_site(database_url, example_ids=[second, first]) as site:
        info = (await (await site.visitor()).get("/api/site")).json()
        assert [example["id"] for example in info["examples"]] == [first]
