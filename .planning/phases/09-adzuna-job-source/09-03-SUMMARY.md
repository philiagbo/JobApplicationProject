---
phase: 09-adzuna-job-source
plan: 03
subsystem: api+ui
tags: [adzuna, companies, picker, scoring, daily-limits]
requires: [09-01, 09-02]
provides:
  - "settings.watched_companies (max 10, names up to 80 characters) saved through PUT /api/settings"
  - "core.title_field and core.WATCHED_POINTS: +10 and the pro 'One of the companies you watch' for any source"
  - "sources.fetch_adzuna(..., companies): one company search each, titles kept only if they match a career field"
  - "GET /api/adzuna/companies (suggestions) and ?name=X (name check)"
  - "db.adzuna_spend(..., poll_limit): automatic checks counted apart from the picker's calls"
  - "CompanyPicker, shown inside AdzunaConnect (Setup step 4 and Settings)"
affects: [09-03 Task 3]
key-files:
  created: [ui/src/components/CompanyPicker.tsx]
  modified: [api/core.py, api/db.py, api/sources.py, api/watcher.py, api/app.py, api/test_core.py, api/test_watcher.py, api/test_api.py, api/test_ui_smoke.py, ui/src/api.ts, ui/src/components/AdzunaConnect.tsx, ui/src/index.css, ui/src/lib/settingsForm.test.ts, api/static]
status: tasks 1 and 2 done; Task 3 (the owner's check) still open
commits: 0
plan_head_before: b10047163c1cc3073858b5ef7838be96ed93b0a2
plan_head_after: b10047163c1cc3073858b5ef7838be96ed93b0a2
---

# Phase 9 Plan 03: Company picker Summary (Tasks 1 and 2)

**The work is NOT committed, and Task 3 is still open.** By instruction nothing was staged or committed; all changes sit unstaged in the
working tree (including the rebuilt `api/static`: old hashed files show as deleted, new ones as untracked). Task 3 is the owner's own check with
the real account. HANDOVER, PROJECT, REQUIREMENTS, ROADMAP and STATE were not touched.

## What was built

- **Scoring:** `title_field(job, fields)` replaces the inline title check in `score` and is reused by the company search. `WATCHED_POINTS = 10`; a
  job whose `company_key` equals a watched company's gets +10 and "One of the companies you watch" (so "NHS Ltd" matches "NHS"; "NHS Scotland" does not).
- **Setting:** `watched_companies` (default `[]`) is trimmed, blanks and repeats (any case) dropped; an 11th gives "You can watch up to 10 companies."
  (400); a name over 80 characters gives 400. Saving it re-scores (already automatic).
- **Search:** `fetch_adzuna` does one search per field, then per company with `company=<name>` and `what_or=<every word of the fields, once>`, the same
  location, distance, salary and age rules, keeping only titles where `title_field` matches. Same ad from two searches is one job.
- **Routes:** `GET /api/adzuna/companies` returns `{"companies": [{name, count}]}`: up to 12, from `top_companies` for the first 3 fields,
  counts added by name (any case), largest first, ties by name, names over 80 characters left out; remembered in memory for the day per set of first
  three fields. `?name=X` runs one `company=X` search and returns `{name, count}`, or 404 with the ADZ-05 text. Both: 400 "Connect Adzuna first." when not
  connected, 429 at the daily limit, 502 on an Adzuna failure; empty name or over 80 characters is a 400 that never reaches Adzuna.
- **Picker:** suggestion buttons ("+ NHS · 312"), a text box with Add, and the Watching list with remove buttons, the ADZ-05/spec wording, all inside
  `AdzunaConnect` once connected. Each change sends only `{"watched_companies": [...]}`. Saves are queued one after another, always sending the newest
  list; a failed save puts the list back and says so. Status region for adds and removes; focus goes to the next suggestion or remove button, the text
  box when none is left, the status line when the text box is disabled at 10.

## Daily limits and the two-minute wait

- **One honest fix to the daily count.** With one counter, the picker's calls (connect 1, suggestions up to 3, name checks) counted against the poll
  limit of 20, so 10 fields + 10 companies (20 searches) could never run on a day the picker was used, and the second poll of a day (a company added
  at noon) was refused although fewer than 30 calls were used. `adzuna_spend(conn, n, limit, poll_limit=None)` now also keeps a `polls` count in the
  same row: automatic checks and Check now keep within 20 of their own searches, and all calls (picker included) within 30. Totals still cannot pass 30
  a day, so a month stays under 930. A poll refused because all calls would pass 30 still says "Today's Adzuna searches are used up. Checking again
  tomorrow." and asks again in an hour with no request. A count saved before this change (no `polls`) counts as 0 polls for that one day.
- **More searches than room.** A check is fields plus companies. With 15 fields and 10 companies the old rule (spend 25 against 20) would refuse
  every poll, so no company would ever be searched, while saying "tomorrow". Now companies come first (each is one search covering every field) and
  fields take the rest: 10 fields searched, warning "Adzuna searched only the first 10 career fields." in Job sources. With no companies it is exactly as
  before (first 20 fields). The timer is `max(12 h, 2 h per search)` over the searches really made.
- **Two minutes.** A real change to `watched_companies` (an add, a remove, or a re-order; not an unchanged or only re-cased-duplicate save) sets
  `adzuna_next_poll` to now + 2 minutes and does not wake Adzuna, so five picks make one check. Cases: timer already due or never set: it also waits
  the 2 minutes, so the picks share one check; wake already set: left alone, that check runs within 30 s and already reads the new list; a career
  field, Location or minimum salary changed in the same save: wakes at once, timer untouched, and that check covers the companies; Adzuna not
  connected: nothing is written (no stale timer, no wake); a pick made while a check is running (after it read the settings): its `finally` sets the
  next check to 2 minutes instead of 12 hours.

## Tests (final run; the browser suite and the six others together, Python 3.9)

| Suite | Exit | Result | Baseline |
|---|---|---|---|
| core | 0 | 109 tests | 107 |
| watcher | 0 | 63 tests | 52 |
| details | 0 | 61 tests | 61 |
| api | 0 | 113 tests | 100 |
| gmail | 0 | 51 tests | 51 |
| setup | 0 | 15 tests | 15 |
| browser (one process, faulthandler wrapper) | 0 | 78 tests | 70 |
| ui unit tests | 0 | 141 pass | 141 |
| lint | 0 | 2 warnings, both in `App.tsx`, there before | |
| type check | 0 | clean | |

The browser suite exited 0 on the last combined run and on a run alone. Two earlier full runs failed: one because of a cross-test leak in my new tests (a
save still running from one test landed in the next test's database; fixed by waiting for the last save in each picker test); one at
`test_toast_layout_320` (a Jobs-page test) under load, which passed alone twice, alone in a full run, and in the next combined run. The cause of that
one is not known; I did not change anything for it.

## Existing tests changed

- `api/test_ui_smoke.py` `test_adzuna_connect_in_setup`: the connection check is now the first call, and the picker's suggestion call follows it
  (the old assertion said it was the only call).
- `api/test_ui_smoke.py` `test_adzuna_keyboard_only`: after Connect, Tab now goes through the companies panel (text box, Add) before Disconnect.
- `ui/src/lib/settingsForm.test.ts`: the `Settings` fixture gains `watched_companies` (the type has it now; it is not a form field).
- Test helpers extended, no assertion weakened: the fake Adzuna in `test_api.py`, `test_watcher.py` and `test_ui_smoke.py` now answers `top_companies`
  and the company filter; `fresh_client()` and the browser `fresh()` clear the in-memory suggestions.

## Deviations from Plan

1. **Separate poll count in `adzuna_spend`** (see above). Not in the plan; needed so the picker cannot starve checks.
2. **Companies take priority over fields** when 20 searches do not fit (see above). Not in the plan; the plan's "fields plus companies" can exceed 20.
3. **Settings validation messages** are the UI's own wording ("You can watch up to 10 companies."), and names over 80 characters are refused, not cut.
4. **A pick during a running check** brings the next check forward to 2 minutes (not in the plan).
5. **Response shape** `{"companies": [...]}` and `{"name", "count"}`, and the suggestions cache keyed by the first three fields only (not location).
6. Suggestion and name-check calls send no location: the spec does not say to, and `top_companies` with `where` was never tried. A company with jobs
   only far from the person is still suggested, and the check then finds nothing near them.

## Not finished or not verified

- Task 3 (the owner's check) and all document updates.
- No live Adzuna call: `top_companies`, the `company` and `what_or` parameters, and the `leaderboard`/`count` fields are used as the orchestrator
  described them, not seen in a live answer by this run. In particular whether `company=<typed name>` matches case-insensitively is unknown, and `what_or`
  was never tried against Adzuna.
- Python 3.12 and Windows were not run. Screen reader behaviour is by reading the markup.
- The "Adzuna" credit label and other 09-02 behaviour were not re-checked beyond the browser suite passing.
- Screenshots (picker with suggestions, with companies watched, at the limit of 10, with the unknown-name message; 1280 and 320 px; light and dark)
  are in `/private/tmp/claude-501/s/948216861135/scratchpad/09-03-shots`, named `<state>-<width>-<scheme>.png`.

## Things in the spec or plan that look wrong

- ADZ-04 says "stop at 20 searches a day, and all Adzuna calls at 30" but 09-01 implemented one shared counter, which this plan's picker breaks (fixed above).
- 09-03 Task 1 says "the number of searches is now fields plus companies" without saying what happens above 20.
- Spec item 8 (the "You can still search for any job" claim in the sign-up table) is still unconfirmed.

## Known Stubs

None.

## Threat Flags

None. The two new routes sit behind the existing local-only check (tested), the typed name is trimmed, capped at 80 characters and sent as one URL
parameter (tested with `&app_id=...` inside the name), and no key, `redirect_url` or other Adzuna link appears in any response or log line (tested).

## Self-Check: PASSED

`CompanyPicker.tsx` and every changed file exist; all suites above were run after the last change and the UI was rebuilt before them. No commit hashes
to check, by instruction.
