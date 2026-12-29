# CLAUDE.md

A research agent that checks its own claims, and searches again when evidence is missing. Read `docs/PROGRESS.md` first, then `docs/PLAN.md`.

## Commands (in `backend/`)
```bash
uv sync
docker compose -f ../docker-compose.dev.yml up -d --wait   # the database, also for the tests
uv run alembic upgrade head
uv run pytest -q
DEV_LOGIN=true uv run uvicorn app.main:create_app --factory --reload   # http://localhost:8000/api/docs
uv run ruff check . && uv run ruff format .
uv run python -m app.cli "question"   # a real run, about 1 cent
uv run python -m evals.second_look hard   # shows the cost; --run runs it, ask the owner first
```

In `frontend/`: `npm run dev` (http://localhost:5174, needs the API on port 8000), `npm test`,
`npm run lint`, `npm run format`, `npm run build`.

`bash deploy/scripts/test_deploy.sh`: deploys, breaks and rolls back with real containers (2-4 minutes).

## Rules
- **Never copy code or prompts from DeepDive**, or from the parts of `../multi-agent-ai-research` that
  came from it (agents, prompts, database, API, tests, evals). It has no licence. Write these new.
- **Every AI call goes through `ask()` in `app/ai.py`, every search through `find_pages()` in
  `app/search.py`.** The retries built into the OpenAI and Anthropic clients stay off: they would not be
  counted.
- Nothing an AI wrote is shown as a fact before `check_sentences()` or a code check has passed it.
- Limits are enforced in code, never only in a prompt. A new limit needs a test that proves it stops.
- Tests never call a paid service. Ask the owner before a run that costs more than a few cents.
- Never print or commit `.env`.

## Where things are (`backend/app/`)
- `graph.py` the order of the work, `agents.py` one function per agent, `prompts.py` their instructions
- `quotes.py` and `sources.py` checks done by code, `steps.py` the audit trail
- `models.py` and `search.py` the connections, with prices and what each error means

- `api.py` the addresses, `questions.py` the rules for starting anything that costs money, `jobs.py` the work
  in the background, `follow_up.py`, `login.py`, `tables.py`. `migrations/` changes the database

## How the API works
- Everything that starts paid work goes through `questions.py`, holds its database lock and checks the
  limits first. Jobs live in the API process: run one process only.
- **Database changes only add things** (a table, a column that may be empty): after a rollback the old
  version runs on the newer database. `migrate.py` applies them on the server.
- After changing `tables.py`: `uv run alembic revision --autogenerate -m "..."`. A test compares both.

## Pages (`frontend/src/`)
- `pages/` one file per address, `components/`, `lib/api.ts` for every request, `lib/types.ts` mirrors `api.py`
- `lib/progress.ts` reads the stage from the texts of the steps ("Read", "Asked for a second look", "Nothing
  new"). Change those texts in the backend and here together.
- Yellow only marks words found in a source or the current step; green, amber and red only mean a verdict.
- Everything from an AI or a web page is shown as text, and links go through `safeUrl()`.

## Deployment (`deploy/`, guide in `docs/DEPLOYMENT.md`)
- Shares AutoShield's server. Never touch its files, containers, ports (8000, 8080) or Nginx site.
- A new outside address in the pages must also be allowed in the security header in `deploy/nginx/`.
- Ask the owner before anything that touches the server or GitHub.

## How the budget works (`app/budget.py`)
- Research can't use what the judge, writer and sentence check need (`reserved_*` in `app/config.py`), so
  a question that reaches a limit still gets an answer. `cut_short_by` holds the reason for the report.
- The highest possible cost is charged before a call and corrected after it.
- `usage` is saved while a plan waits for approval, and a new `RunBudget` continues from it.
