# Progress

The plan is in [PLAN.md](PLAN.md). To resume: read "Now", then continue at the first unticked box.
Tick a box only when its check has passed, then update "Now" and add a line to the log.

## Now
- **Phase:** all six are done. The site is live at
  https://multi-agent-research.duckdns.org
- **Next step:** none planned; the plan is closed to new features
- **Waiting on the owner:** a separate Anthropic key and spending limits on all three accounts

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
- [x] Sign in with a real Google account, on localhost

### 3. React pages
- [x] Ask, sign in, history; a question typed before signing in is kept
- [x] Plan editor: change, swap, remove, undo, start, cancel
- [x] Live progress, with the browser connecting again by itself
- [x] Report: both sides, quotes behind every number, follow-ups, dig deeper
- [x] Audit page: what was searched, kept, rejected and removed, and why
- [x] Sharing with a link that can be switched off; no name and no follow-ups in it
- [x] PDF through the browser's print window; privacy and terms pages
- [x] Tests for the pages, checked by breaking the code on purpose
- [x] Check: works in a real browser, on a phone size, in dark mode and with the keyboard only

### 4. Deployment setup
- [x] Images for the API and the pages, run without root and with memory limits
- [x] Nginx site with HTTPS, security headers, a request limit and live progress that isn't held back
- [x] Server setup script that leaves AutoShield's files alone and takes a broken Nginx site out again
- [x] Deploy script: backup, database change, new version, health check, back to the old one if it fails
- [x] GitHub Actions: tests, a real deploy and rollback on GitHub's machine, build, deploy
- [x] Logs as one JSON object a line, with the time, calls and cost of every question
- [x] Check: deploy and rollback work locally, with real containers

### 5. Go live
Owner:
- [x] DuckDNS name that points to the server: `multi-agent-research.duckdns.org`
- [x] Google: new project, consent screen (External, no logo), web client with the live address and
      two for localhost
- [ ] Separate keys for the server, with monthly limits; Tavily pay-as-you-go off. OpenAI and Tavily have
      their own key; Anthropic still shares one with development

Then:
- [x] GitHub's private address used in all commits, before the repo was public
- [x] Public GitHub repo created and `main` pushed; the tests and the ARM images pass there
- [x] Looked at free memory (600 MB) and disk space (5 GB) on the server, changing nothing
- [x] Server setup: folder, HTTPS certificate, Nginx site, deploy key
- [x] Keys typed in on the server by the owner
- [x] First deploy; from now on every push to `main` that passes the tests goes live
- [x] Google has the addresses of the homepage and the privacy page, and the app is published
- [x] Sign in with a real Google account and ask one real question on the live site
- [x] Check: the site works over HTTPS and AutoShield is still healthy

### 6. Full eval, hand labels, final README
- [x] 24 new statements written, each checked against a source; the rule for success fixed in the code
- [x] Ask first (about 1 cent): the lead agent writes 30 claims for 10 real questions
- [x] Owner: label the claims, before any agent has judged them
- [x] Ask first: run the skeptic test on all of them, twice
- [x] Keep, change or remove the skeptic, as the rule says: removed
- [x] Final README with the real numbers
- [x] Ask first: check the final version once more
- [x] Ask first: merge into `main` and deploy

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
- 2026-12-27: phase 3 done. Decided here:
  - The PDF is the browser's own "save as PDF" with a print layout, so the server needs no PDF program.
  - A shared report shows the answer, the evidence and the steps. Follow-ups stay private.
  - The pages call the thing being tested a "claim"; the code calls it a "finding".
- Checked in Chrome only, with stand-in agents for the live parts and one saved real report for the rest.
  An automatic accessibility check (axe) finds nothing on the pages it was run on, light and dark.
- 2026-12-28: the owner's first question on the site ("main cause of road accidents in India") showed two
  weaknesses, both fixed with tests:
  - The conclusion named the top of one category (over-speeding, 46,075) and never mentioned the larger
    figure in the same document (driver distraction, 1,51,526). The judge now lists all candidates with
    their figures before it concludes, and a plan for such a question must test an answer to the whole of it.
  - The sentences with both figures were written but removed: a table row was quoted without its column
    names, and "4,82,124,46,075" was read as one number. A quoted row now carries its table heading, and code
    checks that the heading stands above that row on the page.
- Replayed on the same plan: before, 0 of 2 written answers gave both figures; after, 3 of 3, and with the
  candidate list 5 of 5 conclusions did too (one full run, four of the judge and writer alone). One
  question only, so a hint and not proof. About $0.07.
- The verdict instructions didn't change, but the evidence can now hold table headings. The evals from
  2026-12-27 were run without that; phase 6 runs them again.
- Known limit: the answer depends on the years in the plan. With "through July 2026" the agents used
  provisional figures where 82 percent of accidents are filed under "Others"; a new plan for the same
  question used the full year 2025 and found over-speeding in 70.2 percent.
- 2026-12-28: phase 4 done. Decided here:
  - Database changes only ever add things, so an older version still works after going back.
  - The database is changed before the containers are replaced. The first version of the script let Docker
    do both, and a failing change had already stopped the working site. The deploy test found it.
  - The deploy key can only run `deploy.sh`, and only for commits on `main`.
- Found by running the whole site behind the real Nginx settings, both fixed:
  - While the API restarts, Nginx sends an error page, and a browser then stops reconnecting for good. The
    page said "Trying again" and never did. It now reconnects by itself (with a test).
  - The security header blocked the styles of Google's button. Styles written inside the page are allowed
    now; scripts still aren't.
- Measured on this computer: 180 MB of memory for the API, 26 MB for the database, 12 MB for the pages;
  live steps reach the page in about a second.
- Not tested yet: the ARM images (GitHub builds them), a real certificate, GitHub Actions itself, and
  signing in with a real Google account. These need phase 5.
- 2026-12-28: a real Google sign-in works on localhost, with a new Google project that has no API keys. The
  app stays in "Testing" for now: Google wants the homepage and privacy page addresses before publishing.
- 2026-12-29: the server has room: 1,013 MB of memory available and 19 GB of disk space.
- 2026-12-29: public on GitHub after a scan of the whole history for keys. The tests, the deploy and rollback
  test and both ARM builds pass there; the deploy job is skipped until the server is set up.
- 2026-12-29: server set up next to AutoShield, which kept running. The address answers over HTTPS with an
  error page until the first deploy.
- 2026-12-29: first deploy. With both sites running the server has 724 MB of memory available; this site's API
  uses 209 MB just after starting.
- 2026-12-29: first real question on the live site: 68 s (10 for the plan, 58 for the research), 8 searches,
  12 AI calls, $0.012. Its conclusion was removed by mistake: the figure check didn't know that "12 LPA" and
  "₹8L" mean lakh, and never checked a figure such as "₹99L". Both fixed with tests; on the saved data of
  that question all four removed texts now pass.
- 2026-12-29: the Google app is published, so anyone with a Google account can sign in.
- 2026-12-29: 3 questions per user instead of 5, decided by the owner. Questions asked before the change count.
- 2026-12-29: phase 6 started. The old tests couldn't show whether the skeptic helps: the first verdicts let no
  false statement through, so there was nothing left to catch. The 24 new ones (`backend/evals/tempting.json`)
  are chosen to mislead: 12 false ones that many pages support (old plans, dropped plans, studies that
  couldn't be repeated) and 12 true ones with a lot of older news against them.
  **Rule, fixed before the first run:** the same first round is followed by three second looks: no skeptic,
  the skeptic as it is, and the skeptic with one stricter rule. Counted over two runs, a skeptic is kept only
  if it lets through at least 3 fewer false statements than no skeptic, from at least 2 different ones, loses at
  most 1 true one and rejects no more true ones. If both pass, the better one is kept. If neither does, the
  skeptic is removed and the project is described differently. Statements labelled unclear don't count.
- 2026-12-29: the lead agent wrote 30 claims for 10 real questions, for $0.0054.
  Sources for and against were collected for each one, without suggesting a label, in a local page
  (`backend/runs/label-sheet.html`, not in git).
- 2026-12-30: the owner labelled the 30 claims (`backend/evals/claims.json`) before any agent had judged them:
  16 true, 3 false, 11 unclear. The unclear ones don't count.
- 2026-12-30: skeptic test run twice on all 54 statements: $0.31, 98 searches, no failures
  (`backend/evals/results/2026-12-30-0104-skeptic.json`). Counted over both runs, 30 false and 56 true:

  | | No skeptic | Skeptic | Stricter |
  |---|---|---|---|
  | False ones let through | 2 | 1 | 2 |
  | True ones accepted | 50 | 40 | 45 |
  | True ones rejected | 0 | 0 | 0 |

  **By the rule: no skeptic.** It caught one more false statement and cost ten true ones, mostly turned into
  "mixed". Limit of this test: without a skeptic only 2 false ones got through, so 3 fewer was out of reach.
  The loss of true ones is reason enough by itself: the rule allows 1.
  The extra search did help: statements left undecided went from 11 to 6, and caught false ones from 21 to 24.
- 2026-12-30: skeptic removed, with the owner's yes: its agent, prompt, "concern" and the search against each
  claim, also in the plan editor. The extra search stays. Reports saved before still open and show their skeptic
  steps. New plans keep an empty `search_against`, so the version before can read them after a rollback.
- 2026-12-30: final version run once on all 54 statements: $0.11, 7 new searches, the rest saved results. Fixed
  before the run: at most 2 of 15 false ones accepted, at least 23 of 28 true ones, no true one rejected.
  **Result: 0, 26 and 0, so it passes.** 12 false ones clearly rejected, 1 mixed, 2 undecided.
- 2026-12-30: phase 6 merged and deployed (`bad145c`). All checks passed; the report saved before still opens.
