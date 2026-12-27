# Multi Agent AI Research

A research agent that argues with itself before it answers.

Ask a question. It suggests 2-3 answers or findings to test and shows you the plan. After you approve,
agents look for evidence for each one and a judge gives a first verdict. What it is about to accept gets a
second look: a skeptic searches for proof that it is wrong, and the judge decides again. You get an answer with a confidence level, the evidence on both sides, and what
would change it.

![How the agents work](docs/agent-flow.png)

**Status:** in development. The agents and the API work; there are no web pages yet. Plan: [docs/PLAN.md](docs/PLAN.md). Progress:
[docs/PROGRESS.md](docs/PROGRESS.md).

## Try it

Needs [uv](https://docs.astral.sh/uv/) and API keys for OpenAI, Anthropic and Tavily. A question costs about
one cent and stops at five.

```bash
cd backend
uv sync
cp .env.example .env        # fill in the keys
uv run python -m app.cli "What are the cyber crime trends in India in the last 5 years?"
```

Or run the API, with its documentation at http://localhost:8000/api/docs:

```bash
docker compose -f ../docker-compose.dev.yml up -d --wait
uv run alembic upgrade head
DEV_LOGIN=true uv run uvicorn app.main:create_app --factory
```

Tests need the database but no keys, and never call a paid service: `uv run pytest -q`

## Thanks

The idea of agents that check their own research was inspired by
[DeepDive](https://github.com/saurabhkaushik120692/deepdive-research-agent). This project has its own
design and code.
