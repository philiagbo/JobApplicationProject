# Handover

**Updated:** 2026-12-19. Read this first when picking the project up.

Job Helper is a local app that finds jobs, ranks them and fills in applications. The person reviews each one and clicks
Submit; the app never does. Every phase in [ROADMAP.md](ROADMAP.md) is built and on `master`. What is left is mostly checks
that need a person, real accounts or a real Windows PC.

## What changed on 2026-12-19

| Change | Notes |
|---|---|
| Job Helper opens in its own Edge or Chrome window, with applications as tabs beside it | `quick/261219-w7c-*`. The default browser is only the fallback |
| Closed jobs are removed by themselves | `quick/261219-x2e-*`. They get the status `expired` and are never deleted |
| Apply queue: newest first, job site filter, Apply now, and a message when no browser can start | `quick/261219-k4r-*` |
| Skip job asks before closing an open tab; hidden CV upload fields are filled or flagged; new briefcase icon | `quick/261219-k4r-*` |
| A dropped connection to the window no longer turns the page white | Commit e877383. Needs Playwright 1.60, so the next start after an update installs it and needs internet |

## What to do next, in order

1. **Automated Windows tests.** None of the 2026-12-19 changes have run on Windows, and they change how the app starts. Run them before
   step 5; the commands are under "How to work on it".
2. **Look at the window on the Mac:** its Dock icon should be the blue briefcase and its toolbar blue. Then try Google sign-in from
   Settings with a real account: sign in, click I've finished signing in on the Job Helper tab, and the window should come back on
   Setup with the step done.
3. **Autofill demo on the Mac** (Phase 5, never recorded as done). Stop the app, then run
   `.venv/bin/python api/test_autofill.py --demo`. Steps are in `phases/05-autofill-worker/05-UAT.md`.
4. **Retry a real SuccessFactors application** (Phase 6, `06-UAT.md` test 4). The fix passes on local pages only. Also check
   that the Questions box has nothing chosen before you act.
5. **Real Windows PC** (Phase 7, `07-07-PLAN.md` Task 4; use `master` where it says `phase-4`). Watch the download and Python
   installer warnings, finish every Setup step with real accounts, then repeat the autofill demo with Edge. Check that Edge shows the
   blue toolbar; the taskbar icon stays Edge's.
6. **Indeed and LinkedIn alerts:** no Indeed job has ever been stored, and the last new LinkedIn one came on 2026-11-27. The reader works on
   the sample emails and reports no errors, so check that the alerts still reach the Gmail inbox (search `from:indeed.com`).
7. **Swipe view** (Phase 4.3): a second click while a card flies off does nothing, and so does removing the card mid-flight.
8. **Paperwork:** no verification report for Phases 4.1, 4.2 and 7, and no summary for plan 07-07.

## Known gaps in the code

| Gap | Where |
|---|---|
| A CV upload field inside its own hidden box, with no label, is neither filled nor flagged (one behind a styled button or label is handled) | `api/autofill.js`, note above `faceOf()` |
| A form field labelled only "Address" is left to the person, because it can mean line 1 or the whole address | `core.find_answer` |
| Answering in the Questions box replaces an existing saved answer to the same question | `db.save_answer`, 06-REVIEW WR-01 |
| A job queued in the moment the job browser is closed stays Waiting with no tab; Continue applying opens it | `autofill.tick`, 06-REVIEW WR-02 |
| LinkedIn and Indeed jobs cannot be checked for expiry, so they leave the Jobs page 30 days after they were found (a guess) | `db.expire_due` |
| A closed job whose page still answers normally, with no closing date, stays listed | `sources.closing` |
| Reed jobs are only checked for expiry while a Reed key is saved | `db.next_expiry_check` |
| Only alert emails in the Gmail inbox, from the exact sender addresses listed, are read; archived or filtered ones are missed | `alerts.ALERTS`, `alerts.fetch_gmail_alerts` |
| If the connection to the window drops, open applications go back to Waiting though their tabs stay open. A drop is the likely cause of the white page seen on 2026-12-19, but it was not confirmed | `autofill._lost_context` |
| On a Mac, closing the window during Google sign-in leaves the browser running with no page; Start.command brings Job Helper back | `autofill.open_app` |
| On Windows the job browser keeps Chrome's or Edge's icon; on both systems so does the Google sign-in window | `browser.set_icon` |
| A Google sign-in window left open while the app restarts is not tracked, and autofill waits until it is closed | `browser.open_signin` |
| Restarting the app stops it following open application tabs; submit there and click Mark as applied | `db.reset_fill` |

## What was tested automatically

| Check | Result |
|---|---|
| Mac, all eight Python test files and the UI unit tests | All pass: 456 and 129 tests (2026-12-19, current `master`) |
| Mac, fresh clone with `Start.command`, Python 3.9, 3.12 and 3.14 | 32 of 32 passed (2026-12-18, not repeated since) |
| Windows, fresh clone with `Start.bat`, Python 3.9, 3.12, 3.14 and the `py` launcher | 40 of 40 passed (2026-12-18, not repeated since) |
| Windows, all eight test files with Edge available | All passed except `test_swipe_keyboard` (2026-12-18). Since fixed, but not rerun on Windows |

These ran on GitHub's Windows Server machines and a developer's Mac, not on a clean home PC. "No internet" and "no Python" were
simulated.

## How to work on it

- **Run:** double-click `Start.command` (Mac) or `Start.bat` (Windows). It opens in the job browser's own
  window, with applications as tabs beside it. The address is http://localhost:8765.
- **Tests:** `.venv/bin/python api/test_<name>.py` for core, api, watcher, gmail, details, setup, autofill and ui_smoke, and
  `npm --prefix ui test`. They never touch your real data.
- **After editing `ui/src`:** run `npm --prefix ui run build` and commit `api/static` with it.
- **Job Helper's own page is controlled by Playwright** in that window, so `window.alert` and `window.confirm` are dismissed unseen. Ask on
  the page instead, as `QueueRow.tsx` does.
- **Windows tests:** `git switch windows-test && git merge master && git push`. GitHub then runs
  `.github/workflows/windows-test.yml`, which exists only on that branch. Results are on the repo's Actions page.
- **Your data** is in `api/data/` (database, CV and the job browser's logins) and is never committed. The repo is public.
- **iCloud:** if the project folder is synced, copies such as `index 2.html` can appear in `api/static`. Delete them.

## Branches

| Branch | Use |
|---|---|
| `master` | Everything current |
| `windows-test` | The Windows workflow plus `master` as it was on 2026-12-18; merge `master` before using it |
| `phase-3`, `phase-4` (GitHub) | Old; everything in them is already on `master` |
