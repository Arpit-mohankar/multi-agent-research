# Plan: Multi Agent AI Research

**Status:** approved by the owner on 2026-12-27. What is done so far is in [PROGRESS.md](PROGRESS.md).

## What it is
A research agent that checks its own claims. It turns a question into 2-3 answers or findings, looks for
evidence for each one, searches again when evidence is missing, and says which hold up and how sure it
is. It works for choices ("Should I...") and open questions ("What are the trends...").

## How it works
Diagram: [agent-flow.md](agent-flow.md)

| Step | Job | Model |
|---|---|---|
| Lead agent | One quick search, then 2-3 findings to test, a search for each, and the topics it left out | OpenAI |
| Your approval | Edit, swap in a left-out topic, approve or cancel | none |
| Research agents | One per finding, at the same time: best evidence for it | OpenAI |
| Judge | Holds up, mixed, does not hold up or not enough evidence, with the reason and a conclusion | Claude, so OpenAI doesn't mark its own work |
| Second look, once at most | An **extra search** fills the gap where the judge couldn't decide. Then the judge decides again | OpenAI, then Claude |
| Writer | Answer, confidence, both sides, what would change it, topics not covered | OpenAI |
| Sentence check | Removes every sentence its evidence doesn't support | Claude |

**Checked by code, not by AI:** every quote must really be on its page, and every number in the report
must be in the evidence it cites. Each source gets a score for who published it and how recent it is;
near-identical texts count once.

**Audit trail:** every agent records each step in plain words: searches, pages, quotes kept or rejected
with the reason, the judge's reasons, removed sentences, time and cost. The same records feed the live
progress and the "How we got this answer" page. LangSmith is the developer's view: full prompts, errors
and speed.

## Limits
| Limit | One question | Normal use | Follow-up |
|---|---|---|---|
| Findings | 3 | 2-3 | 1 |
| Web searches, retries included | 7 | 3-7 | 2 |
| AI calls, retries included | 25 | 6-11 | 10 |
| Second looks | 1 | 0-1 | 0 |
| Time, not counting the wait for approval | 3 minutes | 33-45 seconds | 1 minute |
| AI cost | $0.05 | about 1 cent | $0.02 |

- Code enforces these, and each gets a test proving the run stops. Enough budget is always kept for the
  judge, the writer and the sentence check. A report cut short says "Stopped at the limit, evidence is
  incomplete".
- It stops early if the judge is sure, nothing new is found, or the user presses Cancel.
- For the whole site: 3 questions per user, 10 questions an hour, and AI spending of at most $1 a day. A
  cancelled plan counts as a question; a failure on our side doesn't. One at a time for each user.
- An unapproved plan expires after 24 hours. A double click starts one run. A run cut off by a restart is
  marked failed and never restarts by itself. If API credit runs out, the run stops at once.
- **Tavily:** 1,000 free credits a month; a basic search costs 1, so at least 140 questions a month. We use
  basic search only. Keep Tavily's pay-as-you-go **off**: at $0.008 a search, 7 searches would cost
  about $0.06, more than the AI.

## Digging deeper
- **Question about a report** (5 per report): answered from the saved evidence if possible. If the
  report doesn't cover it, one small round: the same steps with one finding and 2 searches at most. It
  never loops.
- **Dig deeper** on a finding or a left-out topic: a new question with the topic filled in, linked to the
  first report. Same approval and limits as any question, and it counts as one.

## Tech stack
| Part | Used |
|---|---|
| Agents | Python 3.12, LangGraph, OpenAI `gpt-6-luna`, Claude `claude-haiku-5-5`, Tavily basic search |
| Backend | FastAPI, Pydantic, SQLModel, PostgreSQL 16, Server-Sent Events, Google sign-in |
| Frontend | React 19, TypeScript, Vite, Tailwind, shadcn/ui |
| Monitoring | LangSmith, JSON logs, health checks |
| Tests | pytest, ruff, Vitest |
| Deployment | Docker Compose, Nginx, GitHub Actions, GHCR, the AutoShield server, DuckDNS |

- **Written new:** agents, prompts, database, API, tests, evals.
- **Reused from our own earlier work, each file checked first:** page design, Docker, Nginx, GitHub
  Actions, LangSmith tracing, logs, health checks.
- **Not copied:** any DeepDive code or prompts. The README thanks it as the inspiration.

## Phases
| # | Phase | Done when |
|---|---|---|
| 0 | Project setup and the limits | Every limit of a question has a passing test |
| 1 | Agents, sentence check, recorded steps, LangSmith, small eval; run from the terminal | One choice and one open question finish for real; cost measured. **Checkpoint below** |
| 2 | Database, API, approval, Google sign-in, follow-ups, dig deeper, saved steps | A run can be planned, approved, cancelled, read back and followed up |
| 3 | React pages: ask, plan editor, live progress, report, audit, history, sharing, PDF, privacy, terms | They work in a real browser, on a phone size and in dark mode |
| 4 | Deployment setup | Deploy and rollback work locally |
| 5 | Go live | Site works over HTTPS and AutoShield is still healthy |
| 6 | Full eval, about 30 claims labelled by the owner, final README | Real numbers are in the README |

**Checkpoint after phase 1:** the small eval runs the same questions with and without the skeptic. If the
skeptic doesn't catch more wrong findings, the agents are fixed before any page is built.

**Skeptic test in phase 6:** the small evals showed no gain from the skeptic and a little harm: news of a
delay made the judge doubt a true statement. So:
1. Write new statements, and take findings the lead agent wrote for real questions, labelled by the owner.
2. Fix the rule for success, then compare the skeptic as it is with one general rule added for the skeptic
   and the judge: evidence against must show the statement is wrong; news from before the event or general
   criticism is not enough.
3. If the skeptic still catches nothing, remove it, keep the extra search and describe the project
   differently.

**Result, 2026-12-30: removed.** The numbers are in [PROGRESS.md](PROGRESS.md) and the README.

**Closed to new features after this list.** Later, if ever: reusing old research with pgvector, admin
pages, reading PDFs, smarter detection of copied news stories.

## Needed from the owner
- **Before phase 1:** monthly spending limits at OpenAI and Anthropic
- **Before each eval:** a yes to its cost
- **Before phase 5:** a GitHub repo, a DuckDNS name and a Google sign-in client
- **In phase 6:** labelling about 30 claims
