# Phase 7: First-run Setup Guide - Context

**Gathered:** 2026-12-05
**Status:** Ready for planning

<domain>
## Phase Boundary

A new user on a Windows PC gets from a downloaded folder to a working app. `Start.bat` sets up Python packages and starts the app. An in-app `/setup` checklist shows every prerequisite as done or not done from real app state, with click-by-click help, and links to the existing pages rather than duplicating them. A dev-side script produces the downloadable folder (zip) with the pre-built UI.

</domain>

<decisions>
## Implementation Decisions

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

### Added after research (2026-12-05, user-decided)
- **D-25:** Profile gets a small "Cover letter" section (textarea, pre-filled with the default template, saved through the existing `PUT /api/settings` `cover_letter_template`). Setup step 7 links to `/profile#cover-letter`. Supersedes the "no page" gap; D-20's cover-letter rule stands.
- **D-26:** Saved answers (step 8) is done when at least one answer is non-empty AND differs from its question's seeded default (`db.init_db()` seeds 16 rows, 5 with "Prefer not to say"). "Go to" links to the Questions box on `/queue`. A saved-answers manager page stays out of scope. Refines D-20.
- **D-27:** The D-08 redirect happens once per page load at `/` (replaceState). After that, Jobs in the nav shows Jobs. Wait for the first `/api/setup` response before rendering Jobs.
- **D-28:** README.txt is about 6 lines (refines D-23): add the SmartScreen hint ("Windows protected your PC" → More info → Run anyway) and "keep the folder somewhere short, e.g. Desktop".
- **D-30:** Step 7 counts as done once a cover letter is saved, including the unchanged standard text (the person reviewed and accepted it). Clarifies D-20's "(edited from the default)": non-empty `cover_letter_template` is the rule.
- **D-31:** Accepted deviation from D-19 (user, 2026-12-05): `google_signin_done` is written lazily on the next `GET /api/setup` read after the sign-in window has closed, not by a close hook. Closing the window and quitting the app before that read leaves the step unticked; reopening and closing the sign-in window fixes it. Mark with a `# ponytail:` comment.
### Distribution change (2026-12-06, user-decided) — supersedes D-23, D-24, D-28 and the zip parts of 07-02/07-06
- **D-32:** The person clones the GitHub repo and runs it locally on Windows or macOS. No downloadable zip. Updates come from `git pull`. "A downloaded folder" in criterion 1 becomes "a fresh clone".
- **D-33:** The built UI is committed: `api/static/` leaves `.gitignore`. The person needs only Python and git (no Node). A test fails when the committed build is stale against `ui/src` (e.g. rebuild into a temp dir and compare, or a recorded hash of `ui/src` + lockfile); pick the cheapest reliable check. Supersedes 04.2 D-09.
- **D-34:** macOS gets `Start.command` (double-click in Finder, committed executable via git mode 100755) with the same behaviour as `Start.bat` (D-01, D-02 with `python3` and a python.org link, D-04..D-07). Start.bat stays for Windows. Both share the health-wait/open logic already in `app.main()`.
- **D-35:** `package.py`, its tests, the `dist/` ignore entry and the zip-only Start.bat messages ("extract the whole zip") are removed.
- **D-36:** `README.txt` becomes `README.md` (GitHub renders it): get access / clone (or GitHub "Download ZIP" as a fallback), install Python 3.9+, double-click Start.bat (Windows) or Start.command (Mac), how to stop, `git pull` to update, data lives in `api/data`. SmartScreen / Gatekeeper hints only for the Download-ZIP fallback.
- **D-37:** Project docs follow: CLAUDE.md and PROJECT.md "Distribution" constraint, ROADMAP Phase 7 criterion 1. The 07-06 Windows zip check (Task 3) is replaced by one human check on a Windows PC and a Mac in the new plan.

- **D-29:** Step 2 ("What to look for") deep-links to career fields; location lives in Settings "Job sites", so the row's status names it ("Location missing") and its help says where it is.

### Claude's Discretion
- API shape for setup state (e.g. one `GET /api/setup` returning every step's done flag and status, versus the UI combining existing endpoints). The rule that steps are evaluated in Python or derived in `ui/src/lib/` follows existing patterns.
- Names of the new settings flags (setup skipped, Google sign-in done) and where the requirements hash is stored.
- Exact help wording and link URLs (verify they are current at research time), empty and loading states, and how Start.bat finds Python (`py -3` versus `python`) and waits for health.
- Whether the redirect check runs only on `/` or on first load of any page (the minimum is `/`).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope
- `.planning/ROADMAP.md` §"Phase 7: First-run Setup Guide": goal and success criteria (criterion 1 to be reworded per D-03)
- `.planning/PROJECT.md`: Start.bat distribution constraint, Python 3.9/3.12 compatibility
- `PLAN.md`: original Start.bat / README.txt intent (lines ~10, 51, 140)

### UI contracts
- `.planning/UI-MAP.md`: page structure, API contracts the UI consumes
- `.planning/phases/04.2-ui-shell-settings-and-jobs-list/04.2-CONTEXT.md`: router (D-01), no new npm packages without a check (D-03), `node --test` + `lib/` testing (D-04/D-05), smoke test (D-06), `api/static` gitignored (D-09)
- `.planning/phases/07-first-run-setup-guide/07-RESEARCH.md` — integration findings, verified links, Start.bat pitfalls
- `.planning/phases/04.2-ui-shell-settings-and-jobs-list/04.2-UI-SPEC.md`: spacing, typography, tokens — follow it for the Setup page

### Browser
- `api/browser.py`: installed Edge/Chrome only, never a download (D-15); `_executable()` is the check D-17 reuses

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `ui/src/router.ts` (`navigate`, `useRoute`, `onLinkClick`) and the `PAGES` map and nav in `ui/src/App.tsx`: add `/setup` here
- `ui/src/components/GmailConnect.tsx`, `GoogleSignin.tsx` (on Settings): link targets for steps 4 and 6
- `ui/src/pages/Profile.tsx` (sections "Your CV", "Your details"): link target for step 1. `Settings.tsx` sections "What to look for", "Job sites": steps 2 and 3
- `ui/src/usePoll.ts`, `ui/src/api.ts` `request`, `ui/src/lib/errors.ts` `messageFor`
- `ui/src/components/SourceStatus.tsx`: already reads watcher errors (D-21 can reuse its logic)
- Endpoints: `GET /api/profile`, `GET /api/settings`, `GET /api/gmail`, `GET /api/watcher`, `GET /api/answers`, `GET/POST /api/browser/google-signin`, `GET /api/jobs`
- `api/db.py` `DEFAULTS` (settings keys incl. `cover_letter_template: ""`); alert jobs store their board in `jobs.source` (`api/alerts.py`)

### Established Patterns
- Testable logic in `ui/src/lib/*.ts` with colocated `*.test.ts` run by `node --test`; Python tests against a real Flask app on a temp DB (`JOBHELPER_DB`)
- Settings are a flat key/value map with types known in code; `PUT /api/settings` rejects unknown keys, so new flags must be added to `DEFAULTS`
- Errors as `{"error": ...}` with 4xx/5xx; strings are user-facing

### Integration Points
- `App.tsx` nav + route switch; redirect from `/`
- Section ids on Settings/Profile for deep links
- Google sign-in close handler (backend) sets the D-19 flag
- New root files: `Start.bat`, `README.txt`, packaging script

</code_context>

<specifics>
## Specific Ideas

- Start.bat console line: "Close this window to stop Job Helper".
- Python missing message: install 3.12, tick "Add python.exe to PATH", run Start.bat again.
- Job alerts row: "LinkedIn ✓ · Indeed ○ · CV-Library ○ · Totaljobs ○".
- Regression row: "⚠ Gmail login failed: reconnect".
- Start.bat must be tested on the Windows PC (this Mac can't run it), so plan a human check.

</specifics>

<deferred>
## Deferred Ideas

None. The discussion stayed within phase scope (packaging was pulled in because criterion 1 starts from "a downloaded folder").

</deferred>

---

*Phase: 07-first-run-setup-guide*
*Context gathered: 2026-12-05*
