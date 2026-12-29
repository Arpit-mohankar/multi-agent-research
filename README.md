# Multi Agent AI Research

A research agent that checks its own claims, and searches again when evidence is missing.

**Try it live: https://multi-agent-research.duckdns.org** (sign in with Google, 3 free questions)

Ask a question. It suggests 2-3 answers or findings to test and shows you the plan. After you approve,
agents look for evidence for each one and a judge, running on another company's AI, gives a verdict. Where
the judge can't decide, one extra search looks for what is missing and it decides again. You get an answer
with a confidence level, the evidence for and against, and what would change it.

```mermaid
flowchart TB
    subgraph one [1. Plan]
        direction LR
        Q([Your question]) --> L[Lead agent<br/>suggests 2-3 claims] --> U[You check, edit<br/>and approve]
    end
    subgraph two [2. Research]
        direction LR
        R[Research agents<br/>one per claim] --> J[Judge<br/>gives each a verdict] -->|if evidence is missing| X[Extra search<br/>once at most] --> J2[Judge<br/>decides again]
    end
    subgraph three [3. Answer]
        direction LR
        W[Writer<br/>uses only the evidence] --> C[Sentence check<br/>removes unsupported ones] --> A([Answer, confidence<br/>and both sides])
    end
    one --> two --> three
    classDef group fill:none,stroke:#8b949e
    class one,two,three group
```

Code checks what it can, without AI: every quote must really be on its page, and every number in the report
must be in the evidence it cites. Every step is recorded and shown on a "How we got this answer" page.

## Does it work?

The first design had a **skeptic**: an agent that searched for proof against every claim the judge was about to
accept. To find out if it helped, the same first round was judged three ways, on 54 statements, twice. The rule
for keeping the skeptic was [committed before the first run](docs/PROGRESS.md).

| Counted over both runs | No skeptic | Skeptic | Stricter skeptic |
|---|---|---|---|
| False statements accepted, of 30 | 2 | **1** | 2 |
| True statements accepted, of 56 | **50** | 40 | 45 |
| True statements rejected | 0 | 0 | 0 |

It stopped one more false statement and cost ten true ones, most of which became "mixed". **So the skeptic was
removed.** The extra search stayed: over both runs it cut undecided verdicts from 11 to 6, and false statements
clearly rejected went from 21 to 24.

**The version that is online now**, without the skeptic, was then run once on the same statements: it accepted 0 of
15 false and 26 of 28 true ones, and rejected no true one. That is one run, mostly on the same saved search
results, so it shows that nothing broke, not that the agent is always right.

What these numbers can't show:
- Without the skeptic only 2 false statements got through, both times the same one. There was little left to
  catch, so the rule's "at least 3 fewer" was out of reach. The lost true ones alone would have failed it: the
  rule allowed one.
- 24 of the statements were written to mislead by the AI assistant that helped build this, each checked against
  a source. The agent wrote the other 30 for real questions, and the owner labelled them by hand before any
  agent had judged them: 16 true, 3 false, 11 unclear. The unclear ones aren't counted.

Statements and results: [backend/evals](backend/evals). The three-way test itself is `evals/skeptic.py` in
commit `4c16fc6`.

**Built with:** Python, FastAPI, LangGraph, PostgreSQL, React and TypeScript; Docker, Nginx and GitHub Actions.
Plan: [docs/PLAN.md](docs/PLAN.md). Progress: [docs/PROGRESS.md](docs/PROGRESS.md).
Deployment: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Run it yourself

Needs [uv](https://docs.astral.sh/uv/) and API keys for OpenAI, Anthropic and Tavily. A question costs about
one cent and stops at five.

```bash
cd backend
uv sync
cp .env.example .env        # fill in the keys
uv run python -m app.cli "What are the cyber crime trends in India in the last 5 years?"
```

Or run the website. First the API, with its documentation at http://localhost:8000/api/docs:

```bash
docker compose -f ../docker-compose.dev.yml up -d --wait
uv run alembic upgrade head
DEV_LOGIN=true uv run uvicorn app.main:create_app --factory
```

Then the pages, at http://localhost:5174 (needs Node 20.19 or newer):

```bash
cd frontend
npm ci
npm run dev
```

Tests never call a paid service: `uv run pytest -q` in `backend/` (needs the database) and `npm test` in
`frontend/`.

## Thanks


