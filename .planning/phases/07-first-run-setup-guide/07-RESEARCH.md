# Phase 7: First-run Setup Guide - Research

**Researched:** 2026-12-05
**Domain:** Windows batch bootstrap (Start.bat + venv + pip), an in-app Setup checklist (Flask endpoint + React page), a stdlib zip packaging script
**Confidence:** HIGH for in-repo integration points and wheel availability; MEDIUM for Windows batch behaviour (cannot run on this Mac); MEDIUM-LOW for third-party site click paths (several pages blocked fetches, see Assumptions)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

### Start.bat
- **D-01:** Packages install into a `.venv` in the app folder, never globally.
- **D-02:** Any Python 3.9+ is accepted (`py` launcher or `python` on PATH). With no Python, it opens the python.org download page and says, in plain words, to install 3.12, tick "Add python.exe to PATH", then double-click Start.bat again. The window then pauses.
- **D-03:** No Playwright browser download. The app uses the installed Edge or Chrome (`api/browser.py` D-15). **ROADMAP Phase 7 success criterion 1 must be reworded:** replace "installs the packages and the Playwright browser" with "installs the packages". Missing Edge or Chrome is surfaced in the Setup page (D-17), not by Start.bat.
- **D-04:** `pip install` runs only when `requirements.txt` changed since the last successful install, using a stored copy or hash inside `.venv`. The first run always installs.
- **D-05:** Once `/api/health` answers, it opens `http://localhost:8765` in the default browser. The console window stays open and says "Close this window to stop Job Helper".
- **D-06:** If `/api/health` already answers before starting (the app is already running), it just opens the browser tab and exits.
- **D-07:** On failure it shows a plain message and the next step (pip failure: "check your internet and try again"), then pauses until a key is pressed. No log file.

### Setup page placement
- **D-08:** A new `/setup` route in the hand-written router (04.2 D-01) with a "Setup" nav item. Until the required steps are done, `/` redirects to `/setup`.
- **D-09:** The nav item stays permanently. It shows a badge with the number of steps not done (required and optional, plus warnings from D-21), in the same style as the existing nav badges. The badge disappears when everything is done.
- **D-10:** Each step is an expandable row: ✓ or ○ (⚠ for D-21), a title and a one-line status (e.g. "Phone number missing"). Expanding shows the numbered help, the links, and a "Go to …" button. The first not-done step starts expanded.
- **D-11:** "Go to" links jump to the exact section (e.g. `/settings#gmail`), scroll to it and focus it. A "Back to Setup" link shows when the person arrived from Setup. Existing sections need stable ids.

### Required vs optional steps
- **D-12:** Order and required flag:
  1. CV and profile (required)
  2. What to look for (required)
  3. Reed API key (required)
  4. Gmail connection (required)
  5. Job alerts (optional)
  6. Google sign-in in the job browser (optional)
  7. Cover letter (optional)
  8. Saved answers (optional)
- **D-13:** A "Skip for now" link sets a settings flag that stops the D-08 redirect. The nav badge still shows what is missing. Nobody gets trapped by a broken step.

### Done detection (all from real app state)
- **D-14:** CV and profile: done when a CV is uploaded AND the profile name, email and phone are filled. The status names what is missing.
- **D-15:** What to look for: done when there is at least one career field AND a location. Salary is optional (0 means any).
- **D-16:** Reed: done when the key is saved. Gmail: done when `GET /api/gmail` reports connected.
- **D-17:** Edge/Chrome: not one of the 8 steps. When neither is found (reuse `browser.py`'s executable check), a red notice at the top of Setup links to the Edge download.
- **D-18:** Job alerts: tracked per board (LinkedIn, Indeed, CV-Library, Totaljobs), and a board counts once a job with that `source` exists in the DB. The row shows e.g. "LinkedIn ✓ · Indeed ○ · …". The step is done when at least one board has delivered. Before that, the status reads "Waiting for the first alert email" once Gmail is connected.
- **D-19:** Google sign-in: done once the sign-in window has been opened and then closed (stored flag set when the existing sign-in window closes). The step is titled "Sign in to Google once". The app does not inspect the browser profile.
- **D-20:** Cover letter: done when `cover_letter_template` is non-empty (edited from the default). Saved answers: done when at least one answer is saved.
- **D-21:** Regressions: the Reed and Gmail steps also read `GET /api/watcher`. If the last poll for that source failed with an auth or credential error, the row shows ⚠ with a fix-it line (e.g. "Gmail login failed: reconnect") and counts in the badge. This does not re-trigger the redirect.

### Help content
- **D-22:** The help is numbered click-by-click steps with direct links, written for a non-technical person. No screenshots. It covers the Reed API key signup and where to paste it; Google 2-Step Verification and creating an App Password; and setting up job alerts on LinkedIn, Indeed, CV-Library and Totaljobs, sent to the connected Gmail address (show that address).

### README and packaging
- **D-23:** A short `README.txt` in the app root, about 4 lines: double-click Start.bat; if Python is missing it says what to do; close the black window to stop; your data is in `api/data`.
- **D-24:** A dev-side packaging script (Python, stdlib `zipfile`) runs `npm run build` and zips `api/`, `Start.bat` and `README.txt`. It excludes `ui/`, `.venv`, `api/data`, `node_modules`, `__pycache__` and tests where sensible. This produces the "downloaded folder" that criterion 1 starts from (pulls UI-05 packaging forward). `api/static/` stays gitignored (04.2 D-09) and is only in the zip.

### Claude's Discretion
- API shape for setup state (e.g. one `GET /api/setup` returning every step's done flag and status, versus the UI combining existing endpoints). The rule that steps are evaluated in Python or derived in `ui/src/lib/` follows existing patterns.
- Names of the new settings flags (setup skipped, Google sign-in done) and where the requirements hash is stored.
- Exact help wording and link URLs (verify they are current at research time), empty and loading states, and how Start.bat finds Python (`py -3` versus `python`) and waits for health.
- Whether the redirect check runs only on `/` or on first load of any page (the minimum is `/`).

### Deferred Ideas (OUT OF SCOPE)
None. The discussion stayed within phase scope (packaging was pulled in because criterion 1 starts from "a downloaded folder").
</user_constraints>

<phase_requirements>
## Phase Requirements

No requirement IDs are assigned (ROADMAP: "Requirements: TBD"). The planner should map plans to the 5 ROADMAP success criteria (SC-1..SC-5) and D-01..D-24. Suggested ids if REQUIREMENTS.md wants them: SETUP-01 (Start.bat), SETUP-02 (Setup page + state), SETUP-03 (help content), SETUP-04 (packaging).

| ID | Description | Research Support |
|----|-------------|------------------|
| SC-1 | Start.bat: no Python → python.org page + instructions; Python present → installs packages, opens `http://localhost:8765` (reworded by D-03: no Playwright browser download) | "Start.bat design", wheel availability check, `app.py` main block changes |
| SC-2 | First-run Setup checklist until required steps done; reopenable | "Setup state API", router/redirect pattern |
| SC-3 | Each step done/not done from real app state | "Done detection" table incl. seeded-answers trap, watcher auth flag |
| SC-4 | Plain step-by-step help + links (Reed, Google 2SV + App Password, 4 job-alert boards) | "Help content: verified links and steps" |
| SC-5 | Steps link to existing pages instead of duplicating | Deep-link ids map, router hash support, **cover-letter gap (Open Question 1)** |
</phase_requirements>

## Summary

The phase is three small, mostly independent pieces: (1) a ~50-line `Start.bat` that finds Python, builds `.venv`, runs `pip` only when `requirements.txt` changed, and runs `api\app.py`; (2) one new Flask endpoint `GET /api/setup` that evaluates all 8 steps from real state (profile, CV file, settings, keyring, `jobs.source`, answers, watcher status, a stored sign-in flag) plus a hand-written `/setup` page, nav badge and one-shot redirect in the existing React shell; (3) a root-level `package.py` that runs `npm run build` and writes a zip with CRLF-normalised `Start.bat`/`README.txt`. No new Python or npm dependencies are needed (stdlib only).

Four findings change the plan versus CONTEXT: **(a)** the app has no UI for editing `cover_letter_template` and no page that lists saved answers, so D-12 steps 7 and 8 have no "page the app already has" to link to and step 7 can never become done as the app stands (Open Question 1); **(b)** `db.init_db()` seeds 16 answer rows (5 pre-filled with "Prefer not to say"), so "at least one answer saved" must ignore seed rows or it is done on first run; **(c)** the watcher stores auth failures only as free text, so D-21 needs a small explicit `auth` flag (`SourceAuthError`) rather than string matching; **(d)** the existing 47 `goto(BASE …)` smoke tests start on `/` with a fresh DB and would all be redirected to `/setup`, so `fresh()` must set the skip flag.

Start.bat can only be checked statically on this Mac (CRLF, ASCII, required strings, the Python probe expression) plus a Windows human script. To maximise what is testable here, put the "already running → just open the tab" and "wait for health, then open the browser" logic in `api/app.py`'s `__main__` (Python, testable) and keep the batch file to detection, venv, pip, and one `python api\app.py` call.

**Primary recommendation:** One `GET /api/setup` computed in a new `api/setup_state.py` (facts + `done`/`warning` per step, never secrets); status wording and badge/redirect rules as pure functions in `ui/src/lib/setup.ts` with `node --test`; browser open and already-running handling in `app.py`'s `__main__` gated by `JOBHELPER_OPEN=1`; `.gitattributes` `*.bat text eol=crlf`; `package.py` normalises CRLF again at zip time.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Python detection, venv, pip, launch | OS shell (Start.bat) | Python stdlib probe | Runs before any Python of ours exists |
| Already-running check, open browser after health | API / Backend (`app.py` `__main__`) | Start.bat sets `JOBHELPER_OPEN=1` | Testable on this Mac; avoids curl/PowerShell and quoting |
| Step done detection | API / Backend (`setup_state.py`) | — | Needs keyring, filesystem (CV), SQLite, in-memory watcher status; none visible to the browser |
| Status wording, badge count, redirect rule, step order | Browser / Client (`ui/src/lib/setup.ts`) | — | Pure functions, `node --test`; mirrors `lib/sources.ts` `sourceRow` |
| Skip flag, Google sign-in flag | Database (raw settings rows) | API route for skip | Same as `gmail_address`/`gmail_last_poll` raw rows |
| Redirect from `/`, nav badge, deep-link scroll/focus | Browser / Client (App.tsx, router.ts) | — | Hand-written router owns navigation |
| Help text and external links | Browser / Client (static content in `lib/setupSteps.ts`) | — | Static strings; no backend |
| Edge/Chrome presence | API / Backend (`browser._executable()`) | Browser (red notice) | Filesystem check only the backend can do |
| Zip packaging | Dev machine (`package.py`) | npm build | Dev-side only; never shipped |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python stdlib (`zipfile`, `subprocess`, `shutil`, `urllib.request`, `webbrowser`, `threading`) | 3.9+ | Packaging, health probe, open browser | CLAUDE.md "stdlib before deps"; Python 3.9/3.12 target |
| Windows `cmd` batch | Win 10/11 | Start.bat | Locked by PROJECT.md (double-click `Start.bat`) |
| Existing Flask / React / node `--test` | as installed | Endpoint, page, tests | No new packages |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| HTML `<details>/<summary>` | native | Expandable step rows (D-10) | Native, keyboard/AT accessible; no accordion lib (ladder rung 4) |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `app.py` opens the browser | Batch `start "" /b python -c …` waiter, or `curl.exe`/PowerShell loop | Batch quoting is fragile and untestable here; `curl.exe` only ships with Windows 10 1803+ [ASSUMED] |
| Raw settings rows for flags | `DEFAULTS` entries + `PUT /api/settings` | `_clean` rejects a bool for a `False` default (bool is an int subclass, so `isinstance(default, int)` is true and `isinstance(value, bool)` raises), and every PUT triggers `rescore_new` (see quote below) |
| Lazy sign-in flag in `setup_state` | Daemon thread doing `proc.wait()` | Test `FakeProc` has only `poll()`, no `wait()` (`api/test_autofill.py:316-321`), so a wait thread crashes under existing tests |

**Installation:** none. `api/requirements.txt` is unchanged.

**Version verification (done this session):** wheel resolution for the existing pins was checked on this Mac for the target platform with `pip download --only-binary=:all: --platform win_amd64 --python-version {3.9,3.12,3.14} --implementation cp -r api/requirements.txt`. All resolved to wheels, no sdist build needed: `playwright-1.60.0-py3-none-win_amd64.whl`, `lxml-6.2.1-cp312-cp312-win_amd64.whl` (cp39, cp312, cp314), `greenlet-3.5.6-cp312-cp312-win_amd64.whl` (3.2.4 cp39; 3.5.6 cp314), `pypdf-6.21.4`, `python_docx-1.2.0`, `flask-3.1.3`, `keyring-25.7.0`. [VERIFIED: pip download this session]. Caveat: `pip download --platform` evaluates environment markers on the host, so Windows-only `pywin32-ctypes` (keyring dependency on win32) was not downloaded here; it is a pure-Python package pip will fetch on Windows [ASSUMED]. Not tested: win32 (32-bit) or ARM64 Python (A13).

## Package Legitimacy Audit

No external packages are added in this phase (no `pip install`/`npm install` of anything new). The existing `requirements.txt` pins were only re-resolved (above). Audit table intentionally omitted; `gsd-tools query package-legitimacy check` not run because there is nothing new to check.

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
Double-click Start.bat (cwd = folder, via pushd "%~dp0")
  |-- api\app.py missing? --------------------------------> message "extract the zip first" -> pause
  |-- probe: py -3 / python  (-c "sys.exit(sys.version_info < (3, 9))")
  |      fails (none, <3.9, MS Store stub exits non-zero) --> open python.org 3.12 page + instructions -> pause
  |-- .venv\Scripts\python.exe missing or broken? ---------> %PY% -m venv .venv  (fail -> message, pause)
  |-- fc /b api\requirements.txt .venv\requirements.done
  |      differs/missing -------------------------------> .venv python -m pip install -r  (fail -> "check your internet" -> pause)
  |                                                        copy requirements.txt -> .venv\requirements.done
  |-- set JOBHELPER_OPEN=1 ; echo "Close this window to stop Job Helper"
  `-- .venv\Scripts\python.exe api\app.py
         |-- __main__: /api/health already answers? -> webbrowser.open ; exit 0   (D-06; before watcher/autofill start)
         |-- else watcher.start(), autofill.start(), thread: poll /api/health -> webbrowser.open(http://localhost:8765)
         `-- app.run(127.0.0.1:8765)  [blocks; window close = stop]

Browser: GET /  -> index.html -> App.tsx
   |-- usePoll('/api/setup') ---> setup_state(conn): profile + CV file + settings + keyring + jobs.source
   |         + answers (seed-aware) + watcher.STATUS (auth flag) + raw flags + browser._executable()
   |-- first load on "/" and required steps todo and not skipped -> replaceState('/setup')
   |-- nav "Setup" badge = number of steps not done (warn counts)
   `-- /setup page: rows (<details>) -> "Go to" -> /settings#gmail ... (history.state.from = '/setup' => "Back to Setup")
```

### Recommended Project Structure
```
Start.bat                # new, CRLF, ASCII only
README.txt               # new, ~5 lines
package.py               # new, dev-side (repo root)
.gitattributes           # new: *.bat text eol=crlf (and README.txt text eol=crlf)
api/setup_state.py       # new: setup_state(conn) -> dict
api/test_setup.py        # new: Python tests (same plain-script pattern as test_api.py)
api/app.py               # + GET /api/setup, POST /api/setup/skip, __main__ open/already-running
api/sources.py           # + SourceAuthError, raised for Reed 401/403
api/alerts.py            # GmailAuthError now subclasses sources.SourceAuthError
api/watcher.py           # STATUS entry gains "auth": bool
ui/src/pages/Setup.tsx          # new
ui/src/lib/setup.ts + .test.ts  # new: rows, badge count, redirect rule
ui/src/lib/setupSteps.ts        # new: static help + links (or inside setup.ts)
ui/src/router.ts, App.tsx, pages/Settings.tsx, pages/Profile.tsx, components/GmailConnect.tsx, GoogleSignin.tsx  # edits
```

### Pattern 1: Setup state computed in Python, wording derived in the UI lib
**What:** `GET /api/setup` returns facts and flags only; `ui/src/lib/setup.ts` turns them into row title/status/glyph, the badge count and the redirect decision. Mirrors `/api/watcher` (facts) + `lib/sources.ts` `sourceRow` (wording).
**When to use:** every step; keeps secrets out of the browser (the endpoint exposes booleans, the Gmail address and board flags, never the Reed key or App Password).
**Example:**
```python
# api/setup_state.py  (Python 3.9 compatible; sketch, verify names against the quotes below)
import browser, core, db, watcher

BOARDS = ("linkedin", "indeed", "cv-library", "totaljobs")  # jobs.source values written by alerts.alert_job (alerts.py:187,208,242,260,275,293)


def _warn(name, text):
    st = watcher.STATUS.get(name) or {}
    return text if st.get("auth") and not st.get("ok") else ""  # replaced wholesale by the next poll, so a fixed key clears it


def setup_state(conn):
    s, p = db.get_settings(conn), db.get_profile(conn)
    address = watcher.gmail_account(conn)  # swallows KeyringError -> "" (watcher.py:38-47)
    cv = db.cv_file_name()
    seeded = {core.normalise(q): a for q, a in db.SEED_QUESTIONS}
    answered = any(r["answer"] and r["answer"] != seeded.get(r["question"]) for r in db.list_answers(conn))
    boards = {b: conn.execute("SELECT 1 FROM jobs WHERE source = ? LIMIT 1", (b,)).fetchone() is not None for b in BOARDS}
    if browser._signin is not None and not browser.signin_open():  # window was opened, now closed (D-19)
        db.set_raw(conn, "google_signin_done", "1")  # lazily persisted by the poll; ponytail: no wait-thread
    steps = [
        {"id": "cv", "required": True, "done": bool(cv and p["name"] and p["email"] and p["phone"]),
         "missing": [k for k, v in (("cv", cv), ("name", p["name"]), ("email", p["email"]), ("phone", p["phone"])) if not v]},
        {"id": "look", "required": True, "done": bool(s["career_fields"] and s["location"]),
         "missing": [k for k, v in (("career_fields", s["career_fields"]), ("location", s["location"])) if not v]},
        {"id": "reed", "required": True, "done": bool(s["reed_api_key"]), "warning": _warn("reed", "Reed rejected the key: check it") if s["reed_api_key"] else ""},
        {"id": "gmail", "required": True, "done": bool(address), "warning": _warn("gmail", "Gmail login failed: reconnect") if address else ""},
        {"id": "alerts", "required": False, "done": any(boards.values()), "boards": boards, "waiting": bool(address) and not any(boards.values())},
        {"id": "signin", "required": False, "done": db.get_raw(conn, "google_signin_done") == "1"},
        {"id": "cover", "required": False, "done": bool(s["cover_letter_template"].strip())},
        {"id": "answers", "required": False, "done": answered},
    ]
    return {"skipped": db.get_raw(conn, "setup_skipped") == "1", "browser_found": browser._executable() is not None,
            "gmail_address": address, "steps": steps}
```

### Pattern 2: Hash deep links with "came from Setup"
**What:** `router.ts` today drops the hash (`navigate(url.pathname)`) and `navigate` early-returns on `to === location.pathname`. Both must change so `/settings#gmail` works and the page you left is remembered.
**Example:**
```ts
// ui/src/router.ts
export const navigate = (to: string, replace = false) => {
  if (to === location.pathname + location.hash) return
  history[replace ? 'replaceState' : 'pushState']({ from: location.pathname }, '', to)  // history.state.from === '/setup' => show "Back to Setup"
  window.dispatchEvent(new Event('navigate'))
}
// onLinkClick: navigate(url.pathname + url.hash)

// after the page's data has loaded (Settings/Profile render their form only after a fetch):
export function useHashTarget(ready: boolean) {
  useEffect(() => {
    const el = ready ? document.getElementById(location.hash.slice(1)) : null
    if (!el) return
    el.scrollIntoView()
    el.focus() // target must be focusable: an input, or an <h2 tabIndex={-1}>
  }, [ready])
}
```
App.tsx line 59 focuses `main h1` on every route change; skip that when `location.hash` is set, or it steals focus.

### Pattern 3: One-shot redirect, and wait for the first answer
In `App`, hold `usePoll<SetupState>('/api/setup', 30000)` (same shape as `useJobs`), refresh it on every path change (steps are completed on other pages), and redirect once per page load: `if (!redirected.current && setup.data && path === '/' && needsSetup(setup.data)) { redirected.current = true; navigate('/setup', true) }` where `needsSetup = !skipped && steps.some(s => s.required && !s.done)`. Use `replaceState` so Back does not bounce. Render nothing for Jobs until the first response (or error) arrives to avoid a flash of Jobs; on poll error, do not redirect and do not block. A warning (D-21) never makes `needsSetup` true because only `done: false` required steps count and a warning step has `done: true`. Recommendation (discretion): redirect only on the initial load at `/`, not on every later visit to `/`, so the Jobs nav link keeps working after a person returns from a deep link; "Skip for now" remains for the person who wants it gone for good.

### Anti-Patterns to Avoid
- **Putting the Reed key or App Password in `/api/setup`.** Booleans only; `/api/watcher` already follows this ("in-memory status only: never reads settings").
- **`curl`/PowerShell in Start.bat for health.** Python is guaranteed present at that point; use Python in `app.py`.
- **Parenthesised `if (...)` blocks that expand `%VAR%` containing `)`** (e.g. `C:\Program Files (x86)\...`): use `goto` labels instead.
- **Enabling delayed expansion** in Start.bat: a folder name containing `!` is then mangled.
- **Starting watcher/autofill before the already-running check.** `autofill.start()` calls `db.reset_fill`, which requeues the running instance's in-progress jobs (06 D-03). The health check must come first.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Expandable rows | Accordion component/state | `<details open={…}><summary>` | Native a11y; set `open` only from the first response so the 5 s poll never re-toggles a row the person opened or closed |
| Zip creation | `shutil.make_archive` + temp copies | `zipfile.ZipFile.writestr` per kept file | Needs per-file exclude and CRLF rewrite for two files |
| Requirements-changed check | Hashing code | `fc /b api\requirements.txt .venv\requirements.done` | Built into cmd; exit 0 = identical, non-zero = differs or file missing |
| Health wait | Retry loop in batch | 10-line Python loop in `app.py` | Testable on this Mac |
| Gmail/Reed credential errors by text | Substring match on `STATUS[...]["error"]` | `SourceAuthError` flag | Messages are user-facing strings that change |
| Browser presence check | New path probing | `browser._executable()` | Already Edge-then-Chrome, `ProgramFiles(x86)`, `ProgramFiles`, `LOCALAPPDATA` |

**Key insight:** every hard part (venv, pip, health, browser detection, credential store, zip) already exists as stdlib or in-repo code; the phase is glue plus content.

## Runtime State Inventory

Not a rename/refactor/migration phase. Omitted. (New persisted state is limited to two raw settings rows, `setup_skipped` and `google_signin_done`, which need no migration: absent = false.)

## Common Pitfalls

### Pitfall 1: Seeded answers make "Saved answers" done on first run
**What goes wrong:** `db.init_db()` calls `seed_answers`, inserting 16 rows. `len(list_answers) > 0` is true immediately.
**Why:** quoted from `api/db.py`: `("What is your gender?", _OPT_OUT)` ... `_OPT_OUT = "Prefer not to say"` and `conn.executemany("INSERT OR IGNORE INTO answers (question, answer, source) VALUES (?, ?, 'profile')", ...)`. User-saved answers also have `source` `'profile'` (`app.py` `answers_post` passes `"profile"`), so `source` cannot discriminate.
**How to avoid:** done = any row whose `answer` is non-empty and differs from the seed's own default for that normalised question (code above). Test: fresh DB → not done; seed untouched → not done; type an answer into a blank seed → done; `learned` row → done.

### Pitfall 2: Existing smoke tests are redirected to /setup
**What goes wrong:** 47 `page.goto(BASE …)` calls in `api/test_ui_smoke.py`, many on `/`, run on a fresh DB where required steps are todo; the App redirects them.
**How to avoid:** `fresh()` (`api/test_ui_smoke.py:129-135`) also does `db.set_raw(conn, "setup_skipped", "1")`; the new setup smoke tests clear it explicitly. Also `test_shell_navigation` expects `Go to Jobs` to land on a Jobs h1.

### Pitfall 3: D-21 cannot be derived from the current watcher status
**What goes wrong:** `run_fetch` stores `"error": error or "; ".join(warnings) or None`, a free-text string. A bad Reed key surfaces as `SourceError("Reed fetch failed: HTTP Error 401: Unauthorized")` (HTTPError is an OSError subclass, caught by the broad `except (OSError, ...)` in `fetch_reed`); Gmail login failure is `GmailAuthError(APP_PASSWORD_HINT)`.
**How to avoid:** add `class SourceAuthError(SourceError)` in `sources.py`; in `fetch_reed` catch `urllib.error.HTTPError` first and `raise SourceAuthError("Reed rejected the API key")` when `e.code in (401, 403)` (fixed text, never the URL/headers: the key travels in the Basic auth header); make `alerts.GmailAuthError` subclass `sources.SourceAuthError` (still a `SourceError`, so `gmail_put`'s `except alerts.GmailAuthError` then `except sources.SourceError` order is unaffected); in `run_fetch` add `except sources.SourceAuthError as e: error, auth = str(e), True` before the generic `SourceError` branch and write `"auth": auth` into `STATUS[name]`. The key is additive; smoke tests that hand-write STATUS dicts (`test_ui_smoke.py:395`, `:1710`) keep working because setup_state uses `.get("auth")`. Whether Reed returns 401 or 403 for a bad key is [ASSUMED]; accept both. STATUS is in-memory: a regression shows only after a poll in the current run; the Gmail tick is due immediately at start (`last is None`), so within ~30 s.

### Pitfall 4: Cover letter and saved answers have no page to link to (D-12 steps 7, 8; SC-5)
**What goes wrong:** `grep` of `ui/src` finds `cover_letter_template` only in `api.ts`'s `Settings` type; Profile has only "Your CV" and "Your details" sections; nothing lists or edits `/api/answers`. The only answer UI is `QuestionsBox` on the Apply queue (POST `/api/questions`). UI-MAP lists "cover letter template, saved answers" as a later Profile addition. With D-20's "done when non-empty", step 7 is unreachable.
**How to avoid:** see Open Question 1. Recommended: add a minimal "Cover letter" section (textarea + Save via existing `PUT /api/settings {cover_letter_template}`, placeholder list from `api/cover_letter.txt`) on Profile with `<h2 id="cover-letter" tabIndex={-1}>`; step 8 links to `/queue` (questions box) with help "answered as they come up", and is optional.

### Pitfall 5: `location` lives under "Job sites", not "What to look for"
D-15 pairs career fields and location in step 2, but `Settings.tsx` has `location` in the "Job sites" section (`<h2>Job sites</h2>` then `<Field id="location" …>`). Deep link to `/settings#career-fields` for step 2 (field id exists), and make the status say which part is missing; or move the Location field up. Do not link to a section id that holds only half of the step.

### Pitfall 6: Section ids and focus targets
Existing ids (verified in source): `cv-file`, `profile-name`, `profile-email`, `profile-phone` (Profile); `career-fields`, `min-salary`, `location`, `reed-key` (Settings); `gmail-address`, `gmail-password` (only when not connected). Missing: section ids. Add `id` + `tabIndex={-1}` on the `<h2>`s: `your-cv`, `your-details`, `gmail` (GmailConnect renders a different body when connected, so a field id would be missing), `google-signin`, `cover-letter`. Settings/Profile render their forms only after a fetch, so the scroll/focus hook must wait on `ready` (form loaded).

### Pitfall 7: Microsoft Store `python.exe` alias stub
With no Python, `python` resolves to a stub in `%LocalAppData%\Microsoft\WindowsApps`. Run with arguments it prints "Python was not found; run without arguments to install from the Microsoft Store" and exits non-zero (9009 reported) [CITED: bugs.python.org/issue41327 thread, via search]. Because Start.bat probes with `-c "import sys; sys.exit(…)"` and tests the exit code, the stub is treated as "no Python" and never opens the Store (only a no-argument run does). Always redirect `>nul 2>&1 <nul`; `<nul` also protects against any interactive prompt from a launcher.

### Pitfall 8: `py -3` first, `python` second
The python.org installer's PATH checkbox is easy to miss; the `py` launcher is installed regardless ("`Include_launcher` defaults to `1`" [CITED: docs.python.org/3/using/windows.html]) and is found without PATH edits. Probing `py -3` first rescues the person who forgot to tick PATH. Probe with the version test, not `where`, so a launcher with no 3.x or an old 3.8 is rejected. On Python 3.14+ the legacy launcher is superseded by the Python install manager (`py` command still exists) [CITED: same page]; the probe behaves the same. Whether the new manager's `py -3` can prompt to auto-install a runtime when none exists is [ASSUMED]; `<nul` and the version-test exit code contain it.

### Pitfall 9: CRLF
LF-only `.bat` files can mis-parse labels/`goto` on some Windows versions [ASSUMED, widely reported]. The Write tool will create LF. Defences: `.gitattributes` with `*.bat text eol=crlf` (so checkouts are CRLF), convert the working file once (`python3 -c "p='Start.bat'; d=open(p,'rb').read().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n'); open(p,'wb').write(d)"`), and normalise again inside `package.py`. Keep Start.bat ASCII-only (cmd code pages mangle other characters). The zip is the artefact that matters, so the test asserts CRLF on the zip's bytes.

### Pitfall 10: Downloaded `.bat` triggers SmartScreen
A zip downloaded in a browser carries Mark-of-the-Web; extracted files inherit it, and double-clicking `Start.bat` shows "Windows protected your PC". Python files are not blocked. [ASSUMED, well-known behaviour]. Put one line in README.txt: "If Windows says it protected your PC, click More info, then Run anyway." Also tell users to right-click the zip → Extract All (running Start.bat from inside the zip viewer extracts only that file; the `api\app.py` guard prints "Extract the whole folder first").

### Pitfall 11: Debug/reloader, port and console
`app.py` `__main__`: `debug = os.environ.get("JOBHELPER_DEBUG") == "1"`, so it is off for the end user (no reloader, no double start) as long as Start.bat does not set it. `app.run(host="127.0.0.1", port=8765, debug=debug)` binds loopback only, so no Windows Firewall prompt [VERIFIED: api/app.py:408-413]. If a foreign program holds 8765, `app.run` raises `OSError` → non-zero exit → Start.bat prints "another program may be using port 8765" and pauses. The werkzeug dev server logs every request to the console (the UI polls every 5 s), burying the "Close this window to stop Job Helper" line: print that line from Python after start, or set the `werkzeug` logger to WARNING when not debugging (small, optional).

### Pitfall 12: urllib and Windows proxy settings
`urllib.request` reads Windows system proxy settings; on a PC with a proxy configured the `/api/health` probe to `127.0.0.1` could be sent to the proxy [ASSUMED]. Use `urllib.request.build_opener(urllib.request.ProxyHandler({}))` for the probe.

### Pitfall 13: Folder name and path-length
Quote every path; `pushd "%~dp0"` (also copes with UNC paths, where `cd /d` does not). Longest member of the resolved wheels is 91 chars (`lxml/isoschematron/resources/xsl/iso-schematron-xslt1/iso_schematron_skeleton_for_xslt1.xsl`, measured) plus `\.venv\Lib\site-packages\` (25), so a base folder under ~140 characters is safe against MAX_PATH 260. README can say "keep the folder short, like Documents\JobHelper". [Measured; the 260 limit itself is ASSUMED to apply by default].

### Pitfall 14: Sign-in flag edge cases (D-19)
`browser.open_signin` stores the `Popen` in `browser._signin`; `signin_open()` is `_signin is not None and _signin.poll() is None` [VERIFIED: api/browser.py:149-150]. The setup poll persists the flag when `_signin is not None and not signin_open()`. If the app is quit while the window is open, the flag is never set (acceptable per D-19). Edge's "continue running background apps" could keep the process alive after the last window closes on Windows; Phase 6 UAT tested sign-in on the target PC, so this is a watch item for the Windows human check, not a blocker [ASSUMED].

### Pitfall 15: Uncommitted Phase 6 edits
`git status` shows `api/autofill.py` and `api/test_autofill.py` modified (uncommitted G-06-4 work). Phase 7 touches no autofill code under the lazy-flag design, but `test_autofill.py`'s `FakeProc` has only `poll()`; do not add a `wait()`-based thread.

## Code Examples

### Start.bat (sketch; ASCII, CRLF on disk)
```bat
@echo off
setlocal
title Job Helper
pushd "%~dp0"
if not exist "api\app.py" goto :notextracted

rem Python 3.9+ : py launcher first (installed even if PATH was not ticked), then python. The Store stub fails the test.
set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1 <nul && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1 <nul && set "PY=python"
if not defined PY goto :nopython

set "VPY=.venv\Scripts\python.exe"
if not exist "%VPY%" goto :makevenv
"%VPY%" -c "pass" >nul 2>&1 <nul
if errorlevel 1 rmdir /s /q ".venv"
if exist "%VPY%" goto :deps

:makevenv
echo Setting up Job Helper for the first time. This can take a few minutes.
%PY% -m venv .venv
if errorlevel 1 goto :venvfail

:deps
fc /b "api\requirements.txt" ".venv\requirements.done" >nul 2>&1
if not errorlevel 1 goto :run
echo Installing what Job Helper needs. Keep this window open.
"%VPY%" -m pip install --disable-pip-version-check -r "api\requirements.txt"
if errorlevel 1 goto :pipfail
copy /y "api\requirements.txt" ".venv\requirements.done" >nul

:run
set "JOBHELPER_OPEN=1"
echo.
echo Job Helper is starting. Your browser will open in a moment.
echo Close this window to stop Job Helper.
echo.
"%VPY%" api\app.py
if not errorlevel 1 exit /b 0
echo.
echo Job Helper stopped because of a problem. Read the message above.
echo If it mentions port 8765, another program is using it, or Job Helper is already open in another window.
goto :end

:nopython
start "" "https://www.python.org/downloads/release/python-31210/"
echo Python is not installed (Job Helper needs Python 3.9 or newer).
echo 1. In the web page that just opened, download the "Windows installer (64-bit)".
echo 2. Run it. On the first screen tick "Add python.exe to PATH", then click Install Now.
echo 3. When it finishes, double-click Start.bat again.
goto :end

:notextracted
echo Job Helper cannot find its files. Extract the whole zip first (right-click the zip, Extract All), then open Start.bat from the new folder.
goto :end

:venvfail
echo Could not set up Job Helper in this folder. Move the folder somewhere you can write to, like Documents, and try again.
goto :end

:pipfail
echo Could not install what Job Helper needs. Check your internet and try again.

:end
echo.
pause
exit /b 1
```
Notes: `fc /b` exits 0 when identical and non-zero when different or the second file is missing, so first run always installs [ASSUMED from fc behaviour; check on Windows]. The pip marker is written only after a successful install (D-04). `python-31210` page lists the 3.12.10 Windows installers; 3.12.10 is the newest 3.12 entry on the Windows downloads page [VERIFIED: python.org/downloads/windows, fetched this session]. Linking the specific release page, not `/downloads/`, keeps new users on 3.12 (all pinned wheels exist for cp312 on win_amd64, verified) rather than the newest release.
The probe expression: `sys.exit(sys.version_info < (3, 9))` exits 0 on 3.9+ and 1 below [VERIFIED: ran on this Mac with Python 3.x: `< (3, 9)` → exit 0, `< (3, 99)` → exit 1].

### app.py `__main__` additions
```python
import threading, time, urllib.request, webbrowser

URL = "http://localhost:8765"


def _up():
    # no system proxy for loopback; health is the real Job Helper, not just any open port
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:8765/api/health", timeout=2).close()
        return True
    except OSError:
        return False


def _open_when_up():
    for _ in range(120):
        if _up():
            webbrowser.open(URL)
            return
        time.sleep(0.5)


if __name__ == "__main__":
    open_tab = os.environ.get("JOBHELPER_OPEN") == "1"  # set by Start.bat; plain dev runs leave the browser alone
    if _up():  # D-06: before watcher/autofill start; autofill.start() would requeue the running instance's jobs
        if open_tab:
            webbrowser.open(URL)
        raise SystemExit(0)
    debug = os.environ.get("JOBHELPER_DEBUG") == "1"
    # the debug reloader runs this file twice; only the child (WERKZEUG_RUN_MAIN) starts the watcher
    if not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        watcher.start()
        autofill.start()
    if open_tab:
        threading.Thread(target=_open_when_up, daemon=True).start()
    app.run(host="127.0.0.1", port=8765, debug=debug)
```
Existing lines kept verbatim from `api/app.py:407-413` (quoted under Verified in-repo values).

### New routes
```python
@app.get("/api/setup")
def setup_get():
    return jsonify(setup_state.setup_state(get_db()))


@app.post("/api/setup/skip")
def setup_skip():
    db.set_raw(get_db(), "setup_skipped", "1")
    return jsonify(ok=True)
```
(`before_request local_only` already guards every `/api/` route.)

### package.py (dev-side)
```python
import shutil, subprocess, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).parent
TOP = "JobHelper"
SKIP_TOP = {"data", "tests", "samples"}  # api/data = the person's data; tests/samples = dev fixtures


def keep(rel: Path) -> bool:
    return (rel.parts[0] not in SKIP_TOP and "__pycache__" not in rel.parts
            and not rel.name.startswith("test_") and rel.suffix != ".pyc")


def crlf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")  # cmd needs CRLF even if git checked out LF


def build_zip(out: Path, build: bool = True) -> Path:
    if build:
        subprocess.run([shutil.which("npm"), "--prefix", "ui", "run", "build"], cwd=str(ROOT), check=True)
    if not (ROOT / "api" / "static" / "index.html").is_file():
        raise SystemExit("UI not built: run npm --prefix ui run build")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("Start.bat", "README.txt"):
            z.writestr("%s/%s" % (TOP, name), crlf((ROOT / name).read_bytes()))
        for p in sorted((ROOT / "api").rglob("*")):
            if p.is_file() and keep(p.relative_to(ROOT / "api")):
                z.write(p, "%s/api/%s" % (TOP, p.relative_to(ROOT / "api").as_posix()))
    return out


if __name__ == "__main__":
    print(build_zip(ROOT / "dist" / "JobHelper.zip", "--no-build" not in sys.argv))
```
Runtime-required non-`.py` files under `api/` that the exclude rule must keep: `autofill.js` (`autofill.py:25`: `JS = (Path(__file__).parent / "autofill.js").read_text(...)`) and `cover_letter.txt` (`db.py`: `DEFAULT_COVER_LETTER = Path(__file__).parent / "cover_letter.txt"`). Exclude-based rules (not an allow-list) keep them. Add `dist/` to `.gitignore`. `npm --prefix ui run build` is already the documented build (`test_ui_smoke.py` docstring) and runs `tsc -b && vite build` into `../api/static` with `emptyOutDir: true` [VERIFIED: ui/package.json, ui/vite.config.ts], so stale assets cannot leak into the zip.

### Settings flags
`setup_skipped` and `google_signin_done` are raw rows (`db.get_raw`/`db.set_raw`), like `gmail_address`. `get_settings` only returns `DEFAULTS` keys and `save_settings` rejects anything else (so the UI cannot set them through PUT, and `GET /api/settings` never leaks them). No `DEFAULTS` change, no migration.

## Help content: verified links and steps (D-22)

Write as numbered plain steps. Tags show how well each is supported; items marked [ASSUMED] need the Windows/human walk-through (Open Question 4).

**Python (Start.bat message and Setup help):** https://www.python.org/downloads/release/python-31210/ [VERIFIED: listed on python.org/downloads/windows, 3.12.10, 8 Apr 2025]. 3.12.10 is the last 3.12 with Windows installers and 3.12 is in security-fix-only status [ASSUMED: PEP 693]; any installer from 3.9 up is accepted by the probe. Installer checkbox name: "Add python.exe to PATH" [CITED: docs.python.org/3/using/windows.html names the option; its position on the first screen is ASSUMED].

**Edge (D-17 red notice):** https://www.microsoft.com/edge/download (301 → https://explore.microsoft.com/edge/download) [VERIFIED: fetched]. Chrome alternative: https://www.google.com/chrome/ [ASSUMED]. Windows 10/11 ship Edge, so the notice should be rare.

**Reed API key:** page https://www.reed.co.uk/developers/jobseeker titled "Sign up for a reed.co.uk API Key" [CITED: search result for that URL]; developers hub https://www.reed.co.uk/developers (already linked from `Settings.tsx`). Auth is Basic with the key as username and blank password [CITED: reed.co.uk/developers]; Job Helper handles that. The register button's exact flow could not be read (the button is script-driven), so say "open the page, click Register, fill the form, copy the key Reed shows or emails you" [ASSUMED]. Where to paste: Settings → Job sites → "Reed API key" (`#reed-key`), then Save settings.

**Google 2-Step Verification + App Password:** App Passwords page https://myaccount.google.com/apppasswords [CITED: support.google.com/accounts/answer/185833]. 2-Step Verification must be on first: help article https://support.google.com/accounts/answer/185839 [CITED: linked from 185833]; direct settings URL https://myaccount.google.com/signinoptions/twosv [ASSUMED]. App password is a 16-character code shown in groups (Job Helper strips spaces: `gmail_put` does `"".join(body["app_password"].split())`). The App Passwords option is missing for: security-key-only 2SV, work/school accounts, Advanced Protection [CITED: 185833]; changing the Google password revokes app passwords [CITED]. Include these as a "can't see App passwords?" note. Paste into Settings → "Gmail job alerts" (`#gmail`).

**Job alerts (send to the connected Gmail address; show it from `gmail_address`):**
- LinkedIn: https://www.linkedin.com/jobs/ ; search, turn the job-alerts toggle On at the bottom of results, click Manage alerts, choose how often and Email, click Done; up to 20 alerts [CITED: linkedin.com/help/linkedin/answer/a511279, fetched]. Sender the app reads: `jobs-noreply@linkedin.com`.
- Indeed (UK): https://uk.indeed.com/ ; sign in, search title and location, scroll to the bottom of the first results page, enter the email address, click Activate; manage under Settings → Communications settings → Email; daily or weekly [CITED: uk.indeed.com/help/job-seekers/articles/204488890, fetched]. Senders: `donotreply@jobalert.indeed.com` (alerts), `donotreply@match.indeed.com` (matches).
- CV-Library: https://www.cv-library.co.uk/job-alerts ; log in, create from a search, up to 20 alerts, "modify alert"/on-off from the same page [CITED: search results listing cv-library.co.uk/job-alerts and /help/jobs-by-email; both pages returned 403 to the fetch tool, so exact clicks are ASSUMED]. Sender: `admin@cv-library.co.uk`.
- Totaljobs: https://www.totaljobs.com/ ; free account needed; alerts are created from a search and managed in My account → Notifications (help centre https://help.totaljobs.com/s/) [CITED: search summary of help.totaljobs.com; the exact "create alert" button text is ASSUMED]. Senders: `totaljobs@totaljobsmail.com`, `totaljobs@recruit.totaljobsmail.co.uk`.
- All four: "If nothing arrives in a day, check Spam" (Indeed help says alert mail can land in spam) [CITED].

**Google sign-in step:** existing button on Settings ("Sign in to Google", opens `https://accounts.google.com/`, `SIGNIN_URL` in `autofill.py:30`); help: sign in, then close that window.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Legacy `py.exe` launcher | Python install manager supersedes it from 3.14, `py` command kept | Python 3.14 | Probe `py -3` still valid; don't rely on launcher flags beyond `-3` |
| `msedge`/`chrome` channel, no install | Already the project approach (D-15) | Phase 6 | Start.bat must not run `playwright install` (D-03) |

**Deprecated/outdated:** the ROADMAP criterion 1 wording "and the Playwright browser" (D-03 requires the reword: a plan task edits `.planning/ROADMAP.md` line ~266).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | New Python install manager's `py -3` may prompt/auto-install when no runtime exists; contained by `<nul` and exit-code test | Pitfall 8 | A hang or surprise download on a machine with only the install manager and no runtime |
| A2 | Windows Explorer picks up the PATH change so a second double-click works; `py` launcher works regardless | Start.bat | User must sign out/in; mitigated by `py -3` first |
| A3 | LF-only `.bat` can break labels/`goto` | Pitfall 9 | None if CRLF is enforced (it is) |
| A4 | Downloaded `.bat` triggers SmartScreen via Mark-of-the-Web | Pitfall 10 | Missing README hint; user confusion only |
| A5 | Reed returns 401/403 for a bad key | Pitfall 3 | ⚠ never shows for Reed; accept both codes, and test with a faked HTTPError |
| A6 | Reed register-button flow wording | Help content | Wrong help text for step 3 |
| A7 | LinkedIn/Totaljobs/CV-Library exact button labels and manage-alert paths (CV-Library and Totaljobs pages blocked fetches) | Help content | Slightly stale click-by-click text; keep wording generic and re-check on Windows |
| A8 | Edge background mode may keep the sign-in `Popen` alive after the last window closes | Pitfall 14 | Flag never set → step 6 stays ○; skip is allowed (optional step) |
| A9 | Python 3.12 is security-fix-only; EOL Oct 2028 | Help content | None for behaviour |
| A10 | MAX_PATH 260 applies by default on the target PC | Pitfall 13 | README advice unneeded |
| A11 | urllib uses Windows system proxy for loopback | Pitfall 12 | Probe fails behind a proxy; `ProxyHandler({})` removes the risk |
| A12 | `https://myaccount.google.com/signinoptions/twosv` is the 2SV page | Help content | Dead link; fall back to the cited help article URL |
| A13 | win32 (32-bit) and ARM64 Python wheels for the pins not checked | Standard Stack | pip builds fail on those machines; rare |
| A14 | `pywin32-ctypes` is pulled automatically on Windows for keyring | Standard Stack | `keyring` import fails on Windows; confirmed only by the Windows human check |
| A15 | `fc /b` exit codes (0 identical, non-zero otherwise or missing file) | Start.bat | Re-installs every start (harmless but slow) or never installs updates; check on Windows |

## Open Questions (RESOLVED)

1. **Cover letter and saved answers have no editing page (blocks SC-5 and D-20 for step 7).**
   - What we know: `cover_letter_template` is only editable by raw `PUT /api/settings`; `db.cover_letter_text` falls back to `api/cover_letter.txt` when empty. No page lists/edits answers; Queue's `QuestionsBox` saves one answer at a time.
   - What's unclear: whether the user wants a new minimal Cover letter textarea in this phase (small scope increase) or step 7 reworded.
   - Recommendation: add a "Cover letter" section on Profile (textarea prefilled with the default text, placeholders `{job_title} {company} {top_skills} {phone} {email} {name} {date}` listed from `api/cover_letter.txt`, Save via PUT settings). Flag it to the user in plan-check. Step 8 links to `/queue` and stays optional.
   - RESOLVED: D-25 adds the Profile "Cover letter" section, D-30 makes the saved standard text count, and D-26 links step 8 to `/queue#questions`. Closed by 07-01 Task 2 (`cover_letter` and `cover_letter_default` on the profile responses; seed-aware answers) and 07-06 Task 1 (the Cover letter section).
2. **Redirect scope.** Once per page load at `/` (recommended) versus every visit to `/` until done or skipped. D-08 wording supports either; discretion item.
   - RESOLVED: D-27, once per page load at `/` with replaceState and a loading gate. Closed by 07-03 Task 1.
3. **Where `location` is edited** (Pitfall 5): link step 2 to `#career-fields` and name the missing part, or move the Location field. Recommend the former.
   - RESOLVED: D-29, step 2 deep-links to `#career-fields` (`#location` when only location is missing) and its status names the missing part. Closed by 07-03 Task 1 (wording and link target) and 07-05 Task 3 (the deep-link targets).
4. **Third-party click paths** (Reed register, Totaljobs, CV-Library) need a human pass on real accounts; the plan should include a checkpoint that does this and adjusts wording.
   - RESOLVED: the help copy stays deliberately generic (UI-SPEC open item 8) and every link and click path is walked on real accounts in the blocking Windows human check, 07-06 Task 3 (step 9); wording fixes go to gap planning.
5. **README line count.** D-23 says about 4 lines; recommended additions (SmartScreen hint, "keep the folder short") make it 6. Planner decides.
   - RESOLVED: D-28, README.txt is about 6 lines with the SmartScreen hint and the short-folder advice. Closed by 07-02 Task 2.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python + `.venv` | tests, packaging | ✓ | 3.9.6 | — |
| Node / npm | `npm run build`, `npm test` | ✓ | node 22.14.0, npm 10.9.2 | — |
| Google Chrome (macOS) | `api/test_ui_smoke.py` | ✓ | `/Applications/Google Chrome.app` | Edge not installed here |
| Windows PC (Edge/Chrome, Python-free VM) | Start.bat behaviour | ✗ | — | Human-check script (Validation Architecture); static checks here |
| Network (pip, python.org, third-party sites) | pip resolve, link checks | ✓ | — | — |

**Missing dependencies with no fallback:** none for planning. Start.bat execution is only verifiable on Windows (planned human check).

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Plain-script Python tests (`def test_*` collected in `__main__`), `node --test` for `ui/src/lib`, Playwright smoke through installed Chrome/Edge |
| Config file | none (`ui/package.json` `test` script) |
| Quick run command | `.venv/bin/python api/test_setup.py && npm --prefix ui test` |
| Full suite command | `for t in api core watcher gmail details setup autofill; do .venv/bin/python api/test_$t.py; done; npm --prefix ui test; npm --prefix ui run build && .venv/bin/python api/test_ui_smoke.py` |

Baselines measured this session: `test_api.py` ok 71, `test_core.py` 82, `test_watcher.py` 18, `test_gmail.py` 51, `test_details.py` 55, `test_autofill.py` "live browser: ok", `npm test` 104 pass / 0 fail (node `--experimental-strip-types`). `test_ui_smoke.py` not run (needs a fresh build).

### Phase Requirements → Test Map
| Req | Behavior | Test Type | Automated Command | File Exists? |
|-----|----------|-----------|-------------------|-------------|
| SC-2/D-14 | CV + name/email/phone done; `missing` lists the gaps | unit (Flask client, temp DB) | `.venv/bin/python api/test_setup.py` | ❌ Wave 0 |
| D-15 | career fields AND location | unit | same | ❌ |
| D-16 | Reed key saved; Gmail connected (fake keyring `alerts.gmail_password`); response has no key/password | unit | same | ❌ |
| D-18 | per-board flags from `jobs.source`; `waiting` when Gmail connected and none delivered | unit | same | ❌ |
| D-19 | flag persisted when `browser._signin` goes from open to closed (patch with `FakeProc`-like with `poll()`) | unit | same | ❌ |
| D-20 | cover letter non-empty; answers seed-aware (fresh DB not done; blank seed typed → done) | unit | same | ❌ |
| D-21 | `SourceAuthError` from faked `get_json` HTTPError 401 and `GmailAuthError` set `STATUS[...]["auth"]`; setup shows warning, clears after a good poll; warning does not set `needsSetup` | unit (test_watcher pattern) | `.venv/bin/python api/test_watcher.py` + `test_setup.py` | ❌ new cases |
| D-13 | `POST /api/setup/skip` sets `skipped` | unit | `test_setup.py` | ❌ |
| D-06/D-05 | `_up()` true/false; `__main__` path pure functions (patch `urlopen`, `webbrowser.open`) | unit | `test_setup.py` | ❌ |
| D-08/D-09/D-10 | row wording, badge count (todo + warn), `needsSetup`, first-not-done open | unit | `npm --prefix ui test` (`lib/setup.test.ts`) | ❌ |
| D-08/D-11 | redirect once at `/` on fresh DB; skip stops it; deep link scrolls and focuses `#gmail`; Back to Setup shown only from Setup; nav badge | smoke | `.venv/bin/python api/test_ui_smoke.py test_setup_redirect test_setup_deeplink` | ❌ |
| D-24 | zip contents: has `JobHelper/Start.bat`, `README.txt`, `api/app.py`, `api/autofill.js`, `api/cover_letter.txt`, `api/requirements.txt`, `api/static/index.html`; has none of `data/`, `tests/`, `samples/`, `__pycache__`, `test_*.py`, `ui/`, `.venv`, `node_modules`; Start.bat/README bytes contain no bare LF | unit (`build_zip(out, build=False)`; needs `api/static` built) | `test_setup.py` | ❌ |
| SC-1/D-02/D-03/D-07 (static) | Start.bat: ASCII only, CRLF only, contains `pushd "%~dp0"`, `py -3`, `python-31210` URL, `.venv`, `requirements.done`, `pause`, "Close this window to stop Job Helper", `JOBHELPER_OPEN`; does NOT contain `playwright install`, `curl`, `powershell`, `EnableDelayedExpansion` | static unit | `test_setup.py` | ❌ |
| SC-1/D-01..D-07 | real behaviour on Windows | manual | see human check | ❌ |

### Sampling Rate
- **Per task commit:** `.venv/bin/python api/test_setup.py` and/or `npm --prefix ui test` (each < 5 s)
- **Per wave merge:** all Python test files above + `npm --prefix ui test` + `npm --prefix ui run lint`
- **Phase gate:** full suite incl. a fresh `npm --prefix ui run build` and the smoke test green, then the Windows human check

### Wave 0 Gaps
- [ ] `api/test_setup.py`: new file, same boilerplate as `test_api.py` (temp `JOBHELPER_DB`, `sys.path.insert`, runner loop)
- [ ] `ui/src/lib/setup.test.ts`: pure-function tests
- [ ] `api/test_ui_smoke.py`: `fresh()` sets `setup_skipped` (otherwise 47 gotos redirect); add the setup tests
- [ ] `.gitattributes` and CRLF conversion of Start.bat/README.txt before the static test is meaningful

### Windows human check (cannot run on this Mac)
1. Clean Windows 10/11 account or VM with no Python; extract the zip to a folder with a space (e.g. `Desktop\Job Helper`). Double-click Start.bat: python.org 3.12.10 page opens, the plain instructions show, window waits for a key.
2. Install Python 3.12 with "Add python.exe to PATH" ticked; double-click again: venv and pip run, browser opens on Setup, console says "Close this window to stop Job Helper".
3. Double-click Start.bat again while running: a tab opens and the second window closes; no second server.
4. Close the black window: `python.exe` is gone from Task Manager; double-click again, pip is skipped (fast start). Add a comment line to `api\requirements.txt`: pip runs again.
5. Python installed with the PATH box unticked: still starts (via `py -3`). Windows with the Store alias present and no Python: no Store window opens.
6. Unplug the network on first run: "Check your internet and try again" and a pause. Run Start.bat from inside the zip viewer: "extract the whole zip" message.
7. Downloaded-zip SmartScreen prompt wording matches README.
8. In the app: every step goes ○ → ✓ for real (CV upload, fields + location, Reed key, Gmail connect with an App Password, one alert email delivered per board, Google sign-in open/close, cover letter, an answer); a deliberately wrong Gmail App Password and a wrong Reed key show ⚠ within about a minute; each help link opens a live page and the click-by-click text still matches that page.

## Security Domain

### Applicable ASVS Categories (L1)

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (local single-user) | Gmail App Password stays in the OS credential store via `keyring`; unchanged |
| V3 Session Management | no | — |
| V4 Access Control | yes (local) | `local_only` `before_request` already rejects non-local Host/Origin on every `/api/` route [VERIFIED: api/app.py:31-40]; new routes inherit it |
| V5 Input Validation | yes | `POST /api/setup/skip` takes no body; flags written only server-side; `GET /api/setup` takes no input |
| V6 Cryptography | no | none added |
| V8/V14 Data protection, config | yes | `/api/setup` returns booleans, the Gmail address and board flags only; never `reed_api_key` or the App Password; Start.bat sets no secrets and writes no log file (D-07) |
| V10 Supply chain | yes | Start.bat installs only `api/requirements.txt` (bounded pins) over HTTPS; no `--trusted-host`, no `--index-url`; no new packages |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| DNS rebinding / cross-site POST to `/api/setup/skip` | Tampering | existing `local_only` guard (Host + Origin loopback check) |
| Secret leakage through the new endpoint or error text | Information disclosure | fixed-text `SourceAuthError` ("Reed rejected the API key"), never URL/headers (the key is in the auth header); response schema is flags only; test asserts the key string is absent from the JSON |
| Malicious Start.bat variable expansion from folder names | Tampering | quote all paths, no delayed expansion, `goto` not parenthesised blocks |
| Unsigned `.bat` from the internet | Spoofing | user-facing README hint about SmartScreen; no code signing (out of scope) |
| Debug mode exposing the Werkzeug console | Elevation of privilege | `JOBHELPER_DEBUG` unset by Start.bat (default off); loopback bind only |

## Sources

### Primary (HIGH confidence, read in this session)
- `api/app.py`, `api/db.py`, `api/browser.py`, `api/watcher.py`, `api/alerts.py` (lines 20-120, 296-310), `api/autofill.py` (100-180, 820-870), `api/sources.py` (30-125), `ui/src/App.tsx`, `router.ts`, `usePoll.ts`, `api.ts`, `pages/Settings.tsx`, `Profile.tsx`, `Queue.tsx`, `components/SourceStatus.tsx`, `GoogleSignin.tsx`, `GmailConnect.tsx`, `lib/sources.ts`, `ui/package.json`, `vite.config.ts`, `.gitignore`, `api/test_*.py` structure, `.planning/phases/07-first-run-setup-guide/07-CONTEXT.md`
- `pip download --only-binary=:all: --platform win_amd64 --python-version 3.9|3.12|3.14` (this session)
- Baseline test runs (this session)

### Secondary (MEDIUM confidence, fetched official docs)
- https://docs.python.org/3/using/windows.html (launcher, PATH option, `Include_launcher`, install manager)
- https://www.python.org/downloads/windows/ (3.12.10 installers) and https://www.python.org/downloads/release/python-31210/
- https://support.google.com/accounts/answer/185833 (App Passwords prerequisites, unavailable cases, URL)
- https://www.linkedin.com/help/linkedin/answer/a511279 (create/manage alerts)
- https://uk.indeed.com/help/job-seekers/articles/204488890-starting-stopping-and-managing-job-alerts (create/manage)
- https://www.reed.co.uk/developers and /developers/Jobseeker (Basic auth with key as username; sign-up control is script-driven)
- https://explore.microsoft.com/edge/download (301 target of microsoft.com/edge/download)

### Tertiary (LOW confidence, search summaries only)
- CV-Library `/job-alerts` and `/help/jobs-by-email` (403 to fetch), Totaljobs `help.totaljobs.com` articles (fetch failed on TLS), Microsoft Store stub exit code 9009 (bug-tracker comment), Reed rate limits (third-party)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH, stdlib only; wheel availability measured
- Architecture: HIGH for backend/UI integration (all files read); MEDIUM for Start.bat (cannot execute here)
- Pitfalls: HIGH for in-repo traps (seed answers, smoke redirect, watcher text-only errors, missing cover letter UI); MEDIUM for Windows-environment ones
- Help content: MEDIUM-LOW, third-party sites change; needs a human pass

**Research date:** 2026-12-05
**Valid until:** 2027-01-05 for code findings; re-verify third-party links and click paths at execution time (30 days)

## Project Constraints (from CLAUDE.md)
- Ponytail style: stdlib before deps, no unrequested abstractions, shortest working diff; mark deliberate shortcuts with `# ponytail:` comments (e.g. the lazy sign-in flag, the one-shot redirect).
- Flask + stdlib `sqlite3`, one Python process; no new dependencies; data local; `Start.bat` double-click, `http://localhost:8765`.
- Code must run on Python 3.9 (dev) and 3.12 (target): no `X | Y` annotations, use `# type:` comments or `typing`.
- Compliance: no CAPTCHA bypass, no auto-submit (unchanged; this phase adds no submit path).
- Flask `/api/` errors are `{"error": ...}` with 4xx/5xx; never 200 with an error key. No new npm packages without a check (04.2 D-03); testable logic in `ui/src/lib/*.ts` with colocated `*.test.ts`; follow 04.2-UI-SPEC tokens (`--space-*`, `--fs-*`, `.nav-badge`, `.hint`, `.msg-ok/.msg-bad`, `.panel`, `.accent-link` exist in `ui/src/index.css`).
- GSD workflow enforcement: file edits happen through a GSD command; ask before any git commit (memory: show changes and get approval before committing, including GSD subagent commits). This research did not commit.
- Windows target: Start.bat must be human-tested on the Windows PC.

### Verified in-repo values (quoted verbatim; read this session)
- `api/app.py:407-413`: `if __name__ == "__main__":` / `debug = os.environ.get("JOBHELPER_DEBUG") == "1"` / `if not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":` / `watcher.start()` / `autofill.start()` / `app.run(host="127.0.0.1", port=8765, debug=debug)`
- `api/app.py:31-40`: `@app.before_request` `def local_only():` … `return jsonify(error="Forbidden: local requests only"), 403`
- `api/db.py:11-22` DEFAULTS includes `"reed_api_key": ""`, `"cover_letter_template": ""`, `"location": ""`, `"career_fields": []`; `api/db.py:124-141` `_clean`: `if isinstance(default, int): if not isinstance(value, int) or isinstance(value, bool): raise ValueError("%s must be a whole number" % key)`
- `api/db.py:156-167`: `def get_raw(conn, key: str)`, `def set_raw(conn, key: str, value: Optional[str])`
- `api/db.py:377,399-402`: `_OPT_OUT = "Prefer not to say"`; `def seed_answers(conn):` … `"INSERT OR IGNORE INTO answers (question, answer, source) VALUES (?, ?, 'profile')"`
- `api/db.py:522,557-562`: `PROFILE_DEFAULTS = {"name": "", "email": "", "phone": "", "linkedin": "", "skills": []}`; `def cv_file_name() -> str:` `return next((n for n in ("cv.pdf", "cv.docx") if (cv_dir() / n).is_file()), "")`
- `api/watcher.py:38-47` `def gmail_account(conn) -> str:` (returns `""` on `keyring.errors.KeyringError`); `api/watcher.py:102-108` STATUS entry keys `"last_poll"`, `"ok"`, `"last_ok_at"`, `"error"`, `"new"`
- `api/browser.py:103-111` `def _executable():` (Edge then Chrome; `EXE_ROOTS = ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")`); `api/browser.py:149-150` `def signin_open(): return _signin is not None and _signin.poll() is None`
- `api/alerts.py:301-307` ALERTS keys: `"linkedin"`, `"indeed"`, `"indeed-match"`, `"cv-library"`, `"totaljobs"`, `"totaljobs-invite"`; job `source` values written: `alert_job("linkedin", …)`, `alert_job("indeed", …)`, `alert_job("cv-library", …)`, `alert_job("totaljobs", …)`
- `api/alerts.py:31-32` `class GmailAuthError(sources.SourceError):`; `api/sources.py:38-39` `class SourceError(Exception):`
- `api/test_autofill.py:316-321` `class FakeProc:` with only `def poll(self):`
- `ui/src/router.ts:13-17` `export const navigate = (to: string) => { if (to === location.pathname) return` ; `navigate(url.pathname)` in `onLinkClick`
- `ui/src/pages/Settings.tsx`: `<h2>What to look for</h2>`, `id="career-fields"`, `<h2>Job sites</h2>`, `id="location"`, `id="reed-key"`; `Profile.tsx`: `<h2>Your CV</h2>`, `id="cv-file"`, `<h2>Your details</h2>`, `id="profile-name"`, `id="profile-email"`, `id="profile-phone"`; `GmailConnect.tsx`: `<h2>Gmail job alerts</h2>`, `id="gmail-address"`; `GoogleSignin.tsx`: `<h2>Google sign-in</h2>`
