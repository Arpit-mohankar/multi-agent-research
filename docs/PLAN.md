# Plan: Multi Agent AI Research

**Status:** approved by the owner on 2026-12-27. What is done so far is in [PROGRESS.md](PROGRESS.md).

## What it is
A research agent that argues with itself. It turns a question into 2-3 answers or findings, looks for
evidence for **and** against each one, and says which hold up and how sure it is. It works for choices
("Should I...") and open questions ("What are the trends...").

## How it works
![How the agents work](agent-flow.png)

| Step | Job | Model |
|---|---|---|
| Lead agent | One quick search, then 2-3 findings to test, search words for both sides, and the topics it left out | OpenAI |
| Your approval | Edit, swap in a left-out topic, approve or cancel | none |
| Research agents | One per finding, at the same time: best evidence for it | OpenAI |
| Skeptic agents | One per finding, at the same time: best evidence against it | OpenAI |
| Judge | Strong, mixed or weak, with the reason | Claude, so OpenAI doesn't mark its own work |
| Extra search | Once at most, only for what the judge is missing | OpenAI |
| Writer | Answer, confidence, both sides, what would change it, topics not covered | OpenAI |

**Checked by code, not by AI:** every quote must really be on its page. Each source gets a score for who
published it, whether it is the original, how recent it is, and whether separate sources agree. Copies of
one report count once.

## Limits for one question
| Limit | Maximum | Normal use |
|---|---|---|
| Findings | 3 | 2-3 |
| Web searches | 10 | 7 |
| AI calls, retries included | 25 | 9-11 |
| Extra rounds | 1 | 0-1 |
| Time, not counting the wait for approval | 3 minutes | to measure |
| AI cost | $0.05 | 1-2 cents expected, to measure |

- Code enforces these, and each gets a test proving the run stops. Enough budget is always kept for the
  judge and writer, and a report cut short says "Stopped at the limit, evidence is incomplete".
- It stops early if the judge is sure, nothing new is found, or you press Cancel.
- For the whole site: free questions per user, an hourly limit, and AI spending of at most $1 a day.
- An unapproved plan expires after 24 hours. A double click starts one run. A run cut off by a restart is
  marked failed and never restarts by itself. If API credit runs out, the run stops at once.
- **Tavily:** 1,000 free credits a month; a basic search costs 1, so 100-140 questions a month. We use
  basic search only. Keep Tavily's pay-as-you-go **off**: at $0.008 a search, 10 searches would cost
  $0.08, more than the AI.

## What is new and what is reused
- **Written new:** agents, prompts, database, API, tests, evals.
- **Reused from our own earlier work, each file checked first:** page design, Docker, Nginx, GitHub
  Actions, LangSmith tracing, logs, health checks.
- **Not copied:** any DeepDive code or prompts. The README will thank it as the inspiration.
- **Stack:** Python, LangGraph, FastAPI, Postgres, React with shadcn/ui, Docker, on the AutoShield server.

## Phases
| # | Phase | Done when |
|---|---|---|
| 0 | Project setup and the limits | Every limit has a passing test |
| 1 | The agents, run from the terminal | One choice and one open question finish for real; cost measured |
| 2 | Database, API, approval step, Google sign-in | A run can be planned, approved, cancelled and read back |
| 3 | React pages | Plan editor, live progress and report work in a real browser |
| 4 | Deployment setup | Deploy and rollback work locally |
| 5 | Go live | Site works over HTTPS and AutoShield is still healthy |
| 6 | Evals | Measured on questions with known answers, including planted wrong findings |

**Not in the first version:** follow-up questions, share links, reading PDFs.

## Needed from the owner
- **Before phase 1:** copy the API keys into the new `backend/.env`; set monthly spending limits at OpenAI
  and Anthropic
- **Before phase 5:** a GitHub repo, a DuckDNS name and a Google sign-in client
- **Before phase 6:** a yes to the eval cost
