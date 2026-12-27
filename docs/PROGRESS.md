# Progress

The plan is in [PLAN.md](PLAN.md). To resume: read "Now", then continue at the first unticked box.
Tick a box only when its check has passed, then update "Now" and add a line to the log.

## Now
- **Phase:** 3, on the branch `phase-3-pages`. Phase 2 is merged: database, API, approval, Google sign-in,
  follow-ups, dig deeper, saved steps. The second look from phase 1 is kept as a safety check and gap
  filler, not as something that "catches wrong findings"
- **Next step:** the first unticked box of phase 3
- **Waiting on the owner:** nothing now. Before phase 5: a Google sign-in client. Signing in with a real
  Google account is the one part of phase 2 that isn't tested yet

## Phases
### 0. Project setup and the limits
- [x] Backend project, settings, tests, code checks
- [x] Limits of one question: findings, searches, AI calls with retries, second look, time, cost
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
- [x] Skeptic and extra round replaced by one second look
- [x] Checkpoint: the skeptic didn't help enough, so the design was changed and tested again

### 2. Database, API, approval step, Google sign-in
- [x] Tables, first migration, a small local database for development and tests
- [x] Feed the site limits from the database; two requests at once can't both take the last place
- [x] Plans expire after 24 hours; a double click starts one run; a restart marks runs as failed
- [x] Decide whether a cancelled plan uses up one of the user's free questions (yes, see the log)
- [x] Google sign-in, tested with a stand-in for Google; a developer login that only works on localhost
- [x] Follow-ups with their own limits, each tested; dig deeper
- [x] Steps saved for the audit page, and shown live
- [x] Check: a run can be planned, approved, cancelled, read back and followed up, with real services
- [ ] Sign in with a real Google account (needs the owner's Google client; before phase 5)

### 3. React pages
### 4. Deployment setup
### 5. Go live
### 6. Full eval, hand labels, final README
- [ ] Skeptic test on new statements, with and without the stricter rule for evidence against (see PLAN.md)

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
- 2026-12-27: harder test run twice each way: 57 searches, $0.224. False statements let through: 0 of 32
  with the skeptic, 0 of 32 without. Clearly caught: 32 with, 30 without; the difference is one statement
  (intermittent fasting), called mixed both times. True statements accepted: 13 of 16 both ways, none
  rejected. **By the rule fixed before the run, the skeptic doesn't stay as it is.**
- What the tests don't show: the statements and searches were written by us, not by the lead agent, and
  there are only 32 different false statements, so a small error rate could still be hidden.
- 2026-12-27: skeptic and extra round replaced by one second look. Searches per question: 7 at most, was 10.
  The eval now compares the verdicts before and after the second look, inside the same run.
  **Rule, fixed before running the harder test twice (32 judgements of false statements, 16 of true ones):**
  the new design is kept if, after the second look, it lets through none of the 32, accepts at least 13 of
  the 16 and rejects none. The second look may be described as "catches wrong findings" only if it lets
  through at least 3 fewer than the first verdicts did. If it only passes the first part, it is kept as a
  cheap safety check and described as that.
- 2026-12-27: harder test run twice on the second look: $0.107, 7 new searches (the rest were saved results).

  | 32 false and 16 true judgements | First verdicts | After the second look |
  |---|---|---|
  | False, let through | 0 | 0 |
  | False, clearly caught | 25 | 31 |
  | True, accepted | 14 | 13 |
  | True, rejected | 0 | 0 |
  | Undecided | 8 | 2 |

  **First part of the rule met, with nothing to spare (13 of 16): the design is kept. Second part not met:
  don't write that the second look catches wrong findings.** The first verdicts let none through either.
- What the second look did, seen afterwards and not part of the rule: the extra search settled all 8
  undecided verdicts, 7 of them correctly. The skeptic changed 2 verdicts, both for the worse: the same true
  statement (Indian astronaut on the space station) went from accepted to undecided in both runs. The test
  has only 24 different statements, so these are hints, not proof.
- Searches: 4.4 a question in this test, plus 1 for the lead agent. The old design needed at least 6 plus 1.
- 2026-12-27: phase 2 done. Decided here:
  - A cancelled, expired or refused question uses up one of the 5, because its search was paid for. Our own
    failures don't.
  - One question or follow-up at a time for each user. What is running counts at its full cost limit.
  - Jobs run inside the API process, so it must stay one process. After a restart they are marked failed.
  - A follow-up the report covers never searches the web, even if its answer fails the check.
- 2026-12-27: real runs through the API found what the fake services couldn't, all fixed with tests: the figure
  check rejected "12-meter" for "twelve-meter", "30 lakh" from "20-30 lakh", "31" from "31st March" and
  source references such as [3]; a follow-up about the report itself was searched on the web.
- Real numbers: question 33 s, 6 searches, 9 AI calls, $0.007. Follow-up from the report: 3 s, no search,
  $0.0003. Follow-up with a small round: 25 s, 2 searches, 7 AI calls, $0.005.
