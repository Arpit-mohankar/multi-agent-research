# CLAUDE.md

A research agent that argues with itself. Read `docs/PROGRESS.md` first, then `docs/PLAN.md`.

## Commands (in `backend/`)
```bash
uv sync
uv run pytest -q
uv run ruff check . && uv run ruff format .
```

## Rules
- **Never copy code or prompts from DeepDive**, or from the parts of `../multi-agent-ai-research` that
  came from it (agents, prompts, database, API, tests, evals). It has no licence. Write these new.
- **Every AI call goes through `ask()` in `app/ai.py`, every search through `RunBudget.search()`.** Turn
  off the retries built into the OpenAI, Anthropic and Tavily clients: they would not be counted.
- Limits are enforced in code, never only in a prompt. A new limit needs a test that proves it stops.
- Tests never call a paid service. Ask the owner before a run that costs more than a few cents.
- Never print or commit `.env`.

## How the budget works (`app/budget.py`)
- Research can't use what the judge and writer need (`reserved_*` in `app/config.py`), so a question that
  reaches a limit still gets an answer. `cut_short_by` holds the reason for the report.
- The highest possible cost is charged before a call and corrected after it.
- `usage` is saved while a plan waits for approval, and a new `RunBudget` continues from it.
