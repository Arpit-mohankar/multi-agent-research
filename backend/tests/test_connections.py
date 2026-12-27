"""How the errors of each service are understood. Uses fake HTTP answers, never the network."""

from decimal import Decimal

import anthropic
import httpx2
import openai
import pytest
from pydantic import BaseModel

from app.ai import OutOfCredit, TemporaryFailure
from app.budget import RunBudget
from app.config import RunLimits, Settings
from app.models import Models, Request
from app.search import SearchCache, Tavily, find_pages
from app.types import Page


class Answer(BaseModel):
    text: str


def models_with(status: int, body: dict | None = None, error: Exception | None = None) -> Models:
    def respond(request: httpx2.Request) -> httpx2.Response:
        if error:
            raise error
        return httpx2.Response(status, json=body or {})

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    models = Models(Settings(_env_file=None, openai_api_key="x", anthropic_api_key="x"))
    models._openai = openai.AsyncOpenAI(api_key="x", max_retries=0, http_client=http)
    models._claude = anthropic.AsyncAnthropic(api_key="x", max_retries=0, http_client=http)
    return models


def request(model: str) -> Request[Answer]:
    return Request(model, "instructions", "text", Answer, max_tokens=1000)


OPENAI, CLAUDE = "gpt-6-luna", "claude-haiku-5-5"
NO_MONEY_CLAUDE = {
    "type": "error",
    "error": {"type": "invalid_request_error", "message": "Your credit balance is too low"},
}


@pytest.mark.parametrize(
    ("model", "status", "body"),
    [
        (OPENAI, 429, {"error": {"code": "insufficient_quota", "message": "no"}}),
        (CLAUDE, 400, NO_MONEY_CLAUDE),
        (CLAUDE, 402, {}),
    ],
)
async def test_out_of_credit(model, status, body):
    with pytest.raises(OutOfCredit):
        await models_with(status, body).reply(request(model))


@pytest.mark.parametrize("model", [OPENAI, CLAUDE])
@pytest.mark.parametrize("status", [429, 500, 503, 529])
async def test_busy_service_is_worth_a_retry_and_costs_nothing(model, status):
    with pytest.raises(TemporaryFailure) as failure:
        await models_with(status).reply(request(model))
    assert failure.value.cost_usd == 0


@pytest.mark.parametrize("model", [OPENAI, CLAUDE])
async def test_after_a_timeout_the_cost_is_unknown(model):
    with pytest.raises(TemporaryFailure) as failure:
        await models_with(0, error=httpx2.ReadTimeout("slow")).reply(request(model))
    assert failure.value.cost_usd is None


@pytest.mark.parametrize("model", [OPENAI, CLAUDE])
async def test_wrong_key_is_not_retried(model):
    with pytest.raises((openai.AuthenticationError, anthropic.AuthenticationError)):
        await models_with(401).reply(request(model))


@pytest.mark.parametrize("text", ['{"text": "hi"}', '{"text": "h'])
async def test_claude_reply(text):
    body = {
        "id": "m",
        "type": "message",
        "role": "assistant",
        "model": CLAUDE,
        "content": [{"type": "text", "text": text}],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 1_000_000, "output_tokens": 1_000_000},
    }
    models = models_with(200, body)
    if text.endswith("}"):
        reply = await models.reply(request(CLAUDE))
        assert reply.answer.text == "hi"
        assert reply.cost_usd == Decimal("0.60")
    else:
        with pytest.raises(TemporaryFailure):
            await models.reply(request(CLAUDE))


def test_highest_cost_covers_a_language_with_long_characters():
    hindi = Request(OPENAI, "", "साइबर" * 1000, Answer, max_tokens=0)
    assert hindi.max_cost_usd >= Decimal("0.0005")  # 5,000 characters, a token each


def tavily_with(status: int, body: dict | None = None) -> Tavily:
    tavily = Tavily(Settings(_env_file=None, tavily_api_key="x"))
    transport = httpx2.MockTransport(lambda _: httpx2.Response(status, json=body or {}))
    tavily._http = httpx2.AsyncClient(transport=transport, base_url="https://api.tavily.com")
    return tavily


async def test_tavily_errors():
    for status in (432, 433):
        with pytest.raises(OutOfCredit):
            await tavily_with(status).search("x")
    for status in (429, 500):
        with pytest.raises(TemporaryFailure):
            await tavily_with(status).search("x")


async def test_tavily_page_without_text_or_title():
    result = {"url": "https://a.org", "title": None, "content": "part", "raw_content": None}
    pages = await tavily_with(200, {"results": [result]}).search("x")
    assert pages == [Page(url="https://a.org", title="https://a.org", excerpts="part")]


@pytest.mark.parametrize(
    ("given", "date"),
    [
        ("Tue, 10 Sep 2024 00:00:00 GMT", "2024-09-10"),
        ("2024-09-10", "2024-09-10"),
        ("2024-09-10T08:00:00Z", "2024-09-10"),
        ("last week", None),
        (None, None),
    ],
)
async def test_tavily_dates(given, date):
    result = {"url": "https://a.org", "published_date": given}
    assert (await tavily_with(200, {"results": [result]}).search("x"))[0].published == date


class CountingSearch:
    def __init__(self) -> None:
        self.calls = 0

    async def search(self, query: str) -> list[Page]:
        self.calls += 1
        return [Page(url="https://a.org", title="A")]


async def test_same_search_is_paid_once_also_after_a_restart(tmp_path):
    engine, budget = CountingSearch(), RunBudget(RunLimits())
    for query in ("cyber crime India", "Cyber  crime india"):
        assert await find_pages(query, engine, SearchCache(tmp_path), budget)
    assert engine.calls == 1
    assert budget.usage.searches == 1


async def test_old_results_are_searched_again(tmp_path):
    engine, budget = CountingSearch(), RunBudget(RunLimits())
    for _ in range(2):
        await find_pages("x", engine, SearchCache(tmp_path, keep_seconds=0), budget)
    assert engine.calls == 2
