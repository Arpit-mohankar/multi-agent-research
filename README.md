# Multi Agent AI Research

A research agent that argues with itself before it answers.

Ask a question. It suggests 2-3 answers or findings to test and shows you the plan. After you approve,
one group of agents looks for evidence for each one, another looks for proof that it is wrong, and a
judge weighs both sides. You get an answer with a confidence level, the evidence on both sides, and what
would change it.

![How the agents work](docs/agent-flow.png)

**Status:** in development. So far there are the project setup and the limits that keep a question from
using too much time or money. Plan: [docs/PLAN.md](docs/PLAN.md). Progress:
[docs/PROGRESS.md](docs/PROGRESS.md).

## Run the tests

Needs [uv](https://docs.astral.sh/uv/). No API keys and no network calls.

```bash
cd backend
uv sync
uv run pytest -q
```

## Thanks

The idea of agents that check their own research was inspired by
[DeepDive](https://github.com/saurabhkaushik120692/deepdive-research-agent). This project has its own
design and code.
