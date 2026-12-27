# Progress

The plan is in [PLAN.md](PLAN.md). To resume: read "Now", then continue at the first unticked box.
Tick a box only when its check has passed, then update "Now" and add a line to the log.

## Now
- **Phase:** 1, on the branch `phase-1-agents`, at the checkpoint. **Not passed yet:** the skeptic made no
  difference in the small eval, so no pages are built until this is settled
- **Next step:** a harder test, where one-sided sources can mislead
- **Waiting on the owner:** a yes to writing and running it

## Phases
### 0. Project setup and the limits
- [x] Backend project, settings, tests, code checks
- [x] Limits of one question: findings, searches, AI calls with retries, extra round, time, cost
- [x] Cancel and "out of credit" stop calls that are already waiting
- [x] Rules for the site: questions per user, per hour, spending per day
- [x] Check: every limit has a test, and the tests fail when the limit is removed

### 1. The agents, run from the terminal
- [x] OpenAI, Claude and Tavily connections, with their own built-in retries off
- [x] A time limit for each single call
- [x] Budget also kept for the sentence check
- [x] A repeated search uses the saved result; long pages are cut
- [x] Lead, research, skeptic, judge, extra search, writer, sentence check
- [x] Code checks: quotes are really on the page, numbers are in the evidence, source scores
- [x] Every step recorded in plain words; LangSmith tracing
- [x] If the judge fails, the evidence is shown without a verdict; if the writer or the sentence check
      fails, only the conclusion and verdicts are shown. Unchecked sentences are never shown
- [x] Check: one choice and one open question finish for real; cost and time measured, limits adjusted
- [x] Small eval written: 24 statements with known answers, 16 of them false
- [x] Small eval run with and without the skeptic
- [ ] Checkpoint: show that the skeptic helps, or change the design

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
- 2026-12-27: phase 1 agents done. Five real runs of two questions: 33-45 s, 7-9 searches, 10-13 AI calls,
  $0.009-0.012 each. The extra round ran in three of them, once each. LangSmith's cost matched ours.
- 2026-12-27: found by reading the real reports and fixed: a table row such as "10395,14007" was read as one
  number; social media posts used as evidence; plans that couldn't be proved wrong; plans that missed the
  newest year; a direct answer removed because no source states an opinion (now the judge's conclusion is
  shown first, with its figures checked).
- Known limits: the source score is a list of known sites, so good unknown sites score low. A quote that
  joins a table's heading with a later row is rejected. The agents see the best parts and the first 6,000
  characters of a page, not all of it.
- 2026-12-27: small eval run once: 24 statements, 48 searches, $0.096. False statements let through: 0 of 16
  with the skeptic and 0 of 16 without. True statements accepted: 7 of 8 with, 8 of 8 without; the other
  one was called mixed. The test was too easy: well-known myths, where even a search for support finds the
  correction. The research agent also reports evidence against a statement, so the comparison isn't
  one-sided either. Results in `backend/evals/results/`.
- 2026-12-27: figure check fixed: it had rejected "1.43 to 1.46 billion" and "about 53,000" for 52,974.
- 2026-12-27: harder test written (`backend/evals/hard.json`), every answer checked against a source first.
  **Rule, fixed before running it, for 2 runs each (32 judgements of false statements):** the skeptic stays
  as it is if it lets through at least 3 fewer false statements and doesn't reject more true ones. If not,
  it only checks findings the judge is about to accept, and the project isn't described as "the skeptic
  cuts wrong findings".
