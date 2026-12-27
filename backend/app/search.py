"""Web search with Tavily, inside the budget. The same search is never paid for twice."""

import asyncio
import json
import time
from collections import defaultdict
from datetime import datetime
from email.utils import parsedate_to_datetime
from hashlib import sha256
from pathlib import Path
from typing import Protocol

import httpx2
from langsmith import traceable

from app.ai import SECONDS_BEFORE_RETRY, OutOfCredit, TemporaryFailure
from app.budget import LimitReached, RunBudget, StopReason
from app.config import Settings
from app.types import Page

LONGEST_QUERY = 380  # Tavily accepts 400 characters
LONGEST_PAGE = 100_000
DAY = 24 * 3600
# Posts by users: no editor, and often only copies of a real source.
NOT_SEARCHED = [
    *("facebook.com", "instagram.com", "linkedin.com", "pinterest.com", "quora.com", "reddit.com"),
    *("threads.com", "threads.net", "tiktok.com", "twitter.com", "x.com", "youtube.com"),
]


class SearchEngine(Protocol):
    async def search(self, query: str) -> list[Page]: ...


class Tavily:
    def __init__(self, settings: Settings) -> None:
        self._pages = settings.pages_per_search
        self._http = httpx2.AsyncClient(
            base_url="https://api.tavily.com",
            headers={"Authorization": f"Bearer {settings.tavily_api_key.get_secret_value()}"},
            timeout=settings.call_timeout_seconds,
        )

    @traceable(run_type="retriever", name="Tavily")
    async def search(self, query: str) -> list[Page]:
        try:
            response = await self._http.post(
                "/search",
                json={
                    "query": query,
                    "search_depth": "basic",  # 1 credit
                    "max_results": self._pages,
                    "include_raw_content": "text",
                    "include_published_date": True,
                    "safe_search": True,
                    "exclude_domains": NOT_SEARCHED,
                },
            )
        except httpx2.TransportError as error:
            raise TemporaryFailure("Tavily did not answer") from error
        if response.status_code in (432, 433):
            raise OutOfCredit("Tavily")
        if response.status_code == 429 or response.status_code >= 500:
            raise TemporaryFailure("Tavily is busy")
        response.raise_for_status()
        return [
            Page(
                url=result["url"],
                title=result.get("title") or result["url"],
                published=_iso_date(result.get("published_date")),
                excerpts=result.get("content") or "",
                text=(result.get("raw_content") or "")[:LONGEST_PAGE],
            )
            for result in response.json()["results"]
        ]


def _iso_date(text: str | None) -> str | None:
    """Tavily writes "Tue, 10 Sep 2024 00:00:00 GMT" or an ISO date."""
    if not text:
        return None
    for read in (datetime.fromisoformat, parsedate_to_datetime):
        try:
            return read(text).date().isoformat()
        except ValueError:
            continue
    return None


class SearchCache:
    """Saved results, in memory and optionally in a folder, for one day."""

    def __init__(self, folder: Path | None = None, keep_seconds: float = DAY) -> None:
        self._folder = folder
        self._keep_seconds = keep_seconds
        self._saved: dict[str, list[Page]] = {}
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    def lock(self, query: str) -> asyncio.Lock:
        """Two agents with the same search: the second waits for the first one's result."""
        return self._locks[self._key(query)]

    def get(self, query: str) -> list[Page] | None:
        key = self._key(query)
        if key not in self._saved and self._folder:
            file = self._folder / f"{key}.json"
            if file.exists() and time.time() - file.stat().st_mtime < self._keep_seconds:
                pages = json.loads(file.read_text())["pages"]
                self._saved[key] = [Page(**page) for page in pages]
        return self._saved.get(key)

    def put(self, query: str, pages: list[Page]) -> None:
        key = self._key(query)
        self._saved[key] = pages
        if self._folder:
            self._folder.mkdir(parents=True, exist_ok=True)
            content = {"query": query, "pages": [page.model_dump() for page in pages]}
            (self._folder / f"{key}.json").write_text(json.dumps(content))

    @staticmethod
    def _key(query: str) -> str:
        return sha256(" ".join(query.casefold().split()).encode()).hexdigest()[:32]


async def find_pages(
    query: str,
    engine: SearchEngine,
    cache: SearchCache,
    budget: RunBudget,
    wait: float = SECONDS_BEFORE_RETRY,
) -> list[Page] | None:
    """None means every try failed. Each try counts as a search; a saved result does not."""
    query = query[:LONGEST_QUERY]
    async with cache.lock(query):
        saved = cache.get(query)
        if saved is not None:
            return saved
        for attempt in range(1 + budget.limits.max_retries):
            try:
                async with budget.search():
                    if attempt:
                        await asyncio.sleep(wait)
                    pages = await engine.search(query)
            except TemporaryFailure:
                continue
            except OutOfCredit as error:
                budget.search_credit_gone()
                raise LimitReached(StopReason.NO_SEARCH_CREDIT) from error
            cache.put(query, pages)
            return pages
    return None
