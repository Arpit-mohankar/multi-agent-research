# CLAUDE.md

A research agent that argues with itself. Read `docs/PROGRESS.md` first, then `docs/PLAN.md`.

## Commands (in `backend/`)
```bash
uv sync
uv run pytest -q
uv run ruff check . && uv run ruff format .
uv run python -m app.cli "question"   # a real run, about 1 cent
uv run python -m evals.second_look hard   # shows the cost; --run runs it, ask the owner first
```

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

## How the budget works (`app/budget.py`)
- Research can't use what the judge, writer and sentence check need (`reserved_*` in `app/config.py`), so
  a question that reaches a limit still gets an answer. `cut_short_by` holds the reason for the report.
- The highest possible cost is charged before a call and corrected after it.
- `usage` is saved while a plan waits for approval, and a new `RunBudget` continues from it.
