"""The whole API with a real database and fake paid services."""

import asyncio
import json
from contextlib import asynccontextmanager

import httpx2
from fakes import FakeModels, FakeSearch
from sqlalchemy import text

from app.config import Settings
from app.login import GoogleAccount, save_user
from app.main import create_app

QUESTION = "What are the trends in cyber crime?"


class Site:
    def __init__(self, app) -> None:
        self.app = app
        self.clients: list[httpx2.AsyncClient] = []

    async def visitor(self, name: str = "") -> httpx2.AsyncClient:
        """Signed in if a name is given."""
        client = httpx2.AsyncClient(
            transport=httpx2.ASGITransport(self.app), base_url="http://localhost"
        )
        self.clients.append(client)
        if name:
            await self.sign_in(client, name)
        return client

    async def sign_in(self, client: httpx2.AsyncClient, name: str) -> None:
        async def account(token: str, client_id: str) -> GoogleAccount:
            return GoogleAccount(name, f"{name}@example.org", name)

        from app import api

        real, api.check_google_token = api.check_google_token, account
        try:
            response = await client.post("/api/login", json={"credential": "signed"})
        finally:
            api.check_google_token = real
        assert response.status_code == 204

    async def sql(self, statement: str, **values):
        async with self.app.state.sessions.begin() as session:
            result = await session.execute(text(statement), values)
            return result.all() if result.returns_rows else None

    async def add_user(self, name: str) -> int:
        async with self.app.state.sessions() as session:
            return await save_user(session, GoogleAccount(name, "", name))


@asynccontextmanager
async def open_site(database_url: str, models=None, engine=None, **settings):
    options = Settings(_env_file=None, database_url=database_url, **settings)
    app = create_app(options, models or FakeModels(), engine or FakeSearch(), retry_wait=0)
    site = Site(app)
    async with app.router.lifespan_context(app):
        try:
            yield site
        finally:
            for client in site.clients:
                await client.aclose()


async def ask(client, question: str = QUESTION, **more) -> str:
    response = await client.post("/api/questions", json={"text": question, **more})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def show(client, question_id: str) -> dict:
    response = await client.get(f"/api/questions/{question_id}")
    assert response.status_code == 200, response.text
    return response.json()


async def wait_for(client, question_id: str, *statuses: str) -> dict:
    async with asyncio.timeout(5):
        while True:
            question = await show(client, question_id)
            if question["status"] in statuses:
                return question
            await asyncio.sleep(0.01)


async def planned(client, **more) -> str:
    question_id = await ask(client, **more)
    await wait_for(client, question_id, "waiting")
    return question_id


async def finished(client, **more) -> str:
    question_id = await planned(client, **more)
    response = await client.post(f"/api/questions/{question_id}/approve")
    assert response.status_code == 200, response.text
    await wait_for(client, question_id, "done")
    return question_id


async def followed_up(client, question_id: str, question: str = "Which one leads?") -> dict:
    url = f"/api/questions/{question_id}/follow-ups"
    response = await client.post(url, json={"text": question})
    assert response.status_code == 201, response.text
    async with asyncio.timeout(5):
        while True:
            row = (await show(client, question_id))["follow_ups"][-1]
            if row["status"] != "running":
                return row
            await asyncio.sleep(0.01)


async def events_of(client, question_id: str, **headers) -> list[dict]:
    response = await client.get(f"/api/questions/{question_id}/events", headers=headers)
    assert response.headers["content-type"].startswith("text/event-stream")
    events = []
    for block in response.text.strip().split("\n\n"):
        event = dict(line.split(": ", 1) for line in block.split("\n") if ": " in line)
        if "event" in event:
            events.append({**event, "data": json.loads(event["data"])})
    return events
