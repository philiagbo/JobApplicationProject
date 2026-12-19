# Handover

**Updated:** 2026-12-19. Read this first when picking the project up.

Job Helper is a local app that finds jobs, ranks them and fills in applications. The person reviews each one and clicks
Submit; the app never does. Every phase in [ROADMAP.md](ROADMAP.md) is built and on `master`. What is left is mostly checks
that need a person, real accounts or a real Windows PC.

## What to do next, in order

1. **Autofill demo on the Mac** (Phase 5, never recorded as done). Stop the app, then run
   `.venv/bin/python api/test_autofill.py --demo`. Steps are in `phases/05-autofill-worker/05-UAT.md`.
2. **Retry a real SuccessFactors application** (Phase 6, `06-UAT.md` test 4). The fix passes on local pages only. Also check
   that the Questions box has nothing chosen before you act.
3. **Real Windows PC** (Phase 7, `07-07-PLAN.md` Task 4; use `master` where it says `phase-4`). Watch the download and Python
   installer warnings, finish every Setup step with real accounts, then repeat the autofill demo with Edge.
4. **Look at the job browser's icon:** on the Mac its Dock icon should be the blue briefcase, and its toolbar blue. On Windows
   only the toolbar colour changes; check that Edge shows it.
5. **Google sign-in from Job Helper's own window** (new 2026-12-19): click Sign in to Google in Settings, sign in, then click I've
   finished signing in on the Job Helper tab. The window should come back on Setup with the step done.
6. **Swipe view** (Phase 4.3): a second click while a card flies off does nothing, and so does removing the card mid-flight.
7. **Paperwork:** no verification report for Phases 4.1, 4.2 and 7, and no summary for plan 07-07.

## Known gaps in the code

| Gap | Where |
|---|---|
| A CV upload field inside its own hidden box, with no label, is neither filled nor flagged (one behind a styled button or label is handled) | `api/autofill.js`, note above `faceOf()` |
| A form field labelled only "Address" is left to the person, because it can mean line 1 or the whole address | `core.find_answer` |
| Answering in the Questions box replaces an existing saved answer to the same question | `db.save_answer`, 06-REVIEW WR-01 |
| A job queued in the moment the job browser is closed stays Waiting with no tab; Continue applying opens it | `autofill.tick`, 06-REVIEW WR-02 |
| LinkedIn and Indeed jobs cannot be checked for expiry, so they leave the Jobs page 30 days after they were found (a guess) | `db.expire_due` |
| A closed job whose page still answers normally, with no closing date, stays listed | `sources.closing` |
| On a Mac, closing the window during Google sign-in leaves the browser running with no page; Start.command brings Job Helper back | `autofill.open_app` |
| On Windows the job browser keeps Chrome's or Edge's icon; on both systems so does the Google sign-in window | `browser.set_icon` |
| A Google sign-in window left open while the app restarts is not tracked, and autofill waits until it is closed | `browser.open_signin` |
| Restarting the app stops it following open application tabs; submit there and click Mark as applied | `db.reset_fill` |

## What was tested automatically

| Check | Result |
|---|---|
| Mac, fresh clone with `Start.command`, Python 3.9, 3.12 and 3.14 | 32 of 32 passed (2026-12-18, before that day's Profile and sign-in changes) |
| Windows, fresh clone with `Start.bat`, Python 3.9, 3.12, 3.14 and the `py` launcher | 40 of 40 passed (2026-12-18, with that day's changes) |
| Windows, all eight test files with Edge available | All passed except `test_swipe_keyboard`, fixed on 2026-12-19 |

These ran on GitHub's Windows Server machines and a developer's Mac, not on a clean home PC. "No internet" and "no Python" were
simulated.

## How to work on it

- **Run:** double-click `Start.command` (Mac) or `Start.bat` (Windows). It opens in the job browser's own
  window, with applications as tabs beside it. The address is http://localhost:8765.
- **Tests:** `.venv/bin/python api/test_<name>.py` for core, api, watcher, gmail, details, setup, autofill and ui_smoke, and
  `npm --prefix ui test`. They never touch your real data.
- **After editing `ui/src`:** run `npm --prefix ui run build` and commit `api/static` with it.
- **Windows tests:** `git switch windows-test && git merge master && git push`. GitHub then runs
  `.github/workflows/windows-test.yml`, which exists only on that branch. Results are on the repo's Actions page.
- **Your data** is in `api/data/` (database, CV and the job browser's logins) and is never committed. The repo is public.
- **iCloud:** if the project folder is synced, copies such as `index 2.html` can appear in `api/static`. Delete them.

## Branches

| Branch | Use |
|---|---|
| `master` | Everything current |
| `windows-test` | `master` plus the Windows workflow |
| `phase-3`, `phase-4` (GitHub) | Old; everything in them is already on `master` |
