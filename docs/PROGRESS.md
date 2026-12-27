# Progress

The plan is in [PLAN.md](PLAN.md). To resume: read "Now", then continue at the first unticked box.
Tick a box only when its check has passed, then update "Now" and add a line to the log.

## Now
- **Phase:** 0 finished on the branch `phase-0-setup`. Next is phase 1
- **Waiting on the owner:** API keys in `backend/.env`, and monthly spending limits at OpenAI and Anthropic

## Phases
### 0. Project setup and the limits
- [x] Backend project, settings, tests, code checks
- [x] Limits of one question: findings, searches, AI calls with retries, extra round, time, cost
- [x] Cancel and "out of credit" stop calls that are already waiting
- [x] Rules for the site: questions per user, per hour, spending per day
- [x] Check: every limit has a test, and the tests fail when the limit is removed

### 1. The agents, run from the terminal
- [ ] OpenAI, Claude and Tavily connections, with their own built-in retries off
- [ ] A time limit for each single call
- [ ] Budget also kept for the sentence check
- [ ] A repeated search uses the saved result; long pages are cut
- [ ] Lead, research, skeptic, judge, extra search, writer, sentence check
- [ ] Code checks: quotes are really on the page, numbers are in the evidence, source scores
- [ ] Every step recorded in plain words; LangSmith tracing
- [ ] Decide what the user sees if the judge or the writer fails every try
- [ ] Check: one choice and one open question finish for real; cost and time measured, limits adjusted
- [ ] Small eval, with and without the skeptic (ask the owner first), then the checkpoint

### 2. Database, API, approval step, Google sign-in
- [ ] Feed the site limits from the database
- [ ] Plans expire after 24 hours; a double click starts one run; a restart marks runs as failed
- [ ] Decide whether a cancelled plan uses up one of the user's free questions
- [ ] Follow-ups with their own limits, each tested; dig deeper
- [ ] Steps saved for the audit page
- [ ] Check: a run can be planned, approved, cancelled, read back and followed up

### 3. React pages
### 4. Deployment setup
### 5. Go live
### 6. Full eval, hand labels, final README

## Log
- 2026-12-27: plan approved; repo named `multi-agent-research`.
- 2026-12-27: phase 0 done. Chosen here, not in the plan: 5 questions per user and 10 per hour for the
  whole site; research stops at 19 AI calls, 2 minutes or $0.03, and the rest is kept for the judge and
  the writer.
- 2026-12-27: plan extended with follow-ups, dig deeper, sentence check, audit trail, sharing, PDF and an
  earlier small eval. Cut: pgvector, admin pages, smart detection of copied stories.
