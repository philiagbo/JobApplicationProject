---
phase: 08-dashboard
verified: 2026-12-18T00:00:00Z
status: passed
score: 8/8 must-haves verified
covered_files:
  - ".planning/phases/08-dashboard/08-01-PLAN.md"
  - ".planning/phases/08-dashboard/08-01-SUMMARY.md"
  - ".planning/phases/08-dashboard/08-02-PLAN.md"
  - ".planning/phases/08-dashboard/08-02-SUMMARY.md"
  - ".planning/phases/08-dashboard/08-03-PLAN.md"
  - ".planning/phases/08-dashboard/08-03-SUMMARY.md"
  - ".planning/phases/08-dashboard/08-04-PLAN.md"
  - ".planning/phases/08-dashboard/08-04-SUMMARY.md"
  - "api/app.py"
  - "api/db.py"
  - "api/test_api.py"
  - "api/test_autofill.py"
  - "api/test_ui_smoke.py"
  - "ui/src/App.tsx"
  - "ui/src/components/QuestionsBox.tsx"
  - "ui/src/components/SourceTable.tsx"
  - "ui/src/components/StatTiles.tsx"
  - "ui/src/index.css"
  - "ui/src/lib/dashboard.test.ts"
  - "ui/src/lib/dashboard.ts"
  - "ui/src/lib/queue.test.ts"
  - "ui/src/lib/queue.ts"
  - "ui/src/pages/Dashboard.tsx"
covered_digest: "v3:sha256:b5f376060f3897ec3c73a9a96c06766341fae9df54bdfc3c9f074ebb4a4f1963"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: 8/8
  gaps_closed: []
  gaps_remaining: []
  regressions: []
---

# Phase 8: Dashboard Verification Report

**Phase Goal (current ROADMAP):** The person sees how their search is going: weekly stats (found, queued, applied, dismissed this week vs last week, per source, average match score of applied jobs)
**Verified:** 2026-12-18
**Status:** passed
**Re-verification:** Yes. The earlier report (2026-12-17) went stale when quick task 261217-uq1 (commit 8771764) removed Profile gaps from the Dashboard (D-16 in 08-CONTEXT.md). Checked against HEAD 024a68e.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Weekly stats: found, queued, applied, dismissed, this week vs last week, on /dashboard | VERIFIED | `db.stats` (api/db.py:232-254) returns `{days, this_week, last_week}`. `Dashboard.tsx` polls `/api/stats` and renders `StatTiles` (4 count tiles with `deltaLine` plus the average tile). `App.tsx:118` mounts `<Dashboard />` at `/dashboard`. `test_stats_found_window`, `test_stats_status_counts` and `test_stats_two_weeks` pass. |
| 2 | Per source | VERIFIED | `stats()` fills `by_source` for every metric. `SourceTable.tsx` and `sourceRows` list sources with `<progress>` bars, sorted by found, hiding sources at 0 in both weeks. Covered in `dashboard.test.ts` (UI 127 pass) and `test_dashboard_page`. |
| 3 | Average match score of applied jobs, both weeks | VERIFIED | `stats()` takes AVG(jobs.score) over `applied` events per window (null when none). `avgText` and `avgDelta` render "—" and the neutral lines; they are tested in `dashboard.test.ts`. |
| 4 | Status log is correct (D-01 to D-03): one event per counted change, none for worker tab moves or the startup reset, undo deletes the matching event, backfill once | VERIFIED (behavioral) | `_log_status`, and the undo DELETE inside the `with conn:` of `set_status`. `fill_set` logs only on `applied`. The backfill is guarded by the `status_events_backfilled` setting (db.py:120). Named tests pass: `test_status_events_logged`, `test_status_events_undo`, `test_status_events_backfill`, `test_status_events_backfill_once`, and `test_autofill.py::test_fill_set_guard` (claim, queued, ready and needs_input log nothing; `applied` logs one event). |
| 5 | Wording lib (deltaLine, avgText/avgDelta, sourceRows, isEmpty, tile labels) | VERIFIED | `ui/src/lib/dashboard.ts` read in full; it matches 08-02's truths (arrow plus Up/Down word, "Same as last week", rounding, source sort, empty rule). The `node --test` suite passes. |
| 6 | Empty, error and loading states | VERIFIED | `Dashboard.tsx` has "Loading your dashboard…" with `aria-busy`, the load-error alert with "Try loading again", the "Could not refresh…" status, and the empty note with Setup and Settings links. `test_dashboard_errors` and `test_dashboard_empty` pass in the Playwright smoke suite. |
| 7 | 320px and 1280px layout; delta direction not carried by colour | VERIFIED | `test_dashboard_layout_320` passes in Chromium (light and dark). The Dashboard CSS block uses no red/green token and tile numbers/bars use `--muted`/`--border`. The user spot-checked the page on 2026-12-18 ("I'm happy with the dashboard"), which covers the layout, light/dark, delta arrows, bars and focus ring. |
| 8 | "Asked in {n} applications" wording on the Apply queue (D-15, kept by D-16) | VERIFIED | `queue.ts:56` `timesAsked`; `queue.test.ts` asserts both forms. |

**Score:** 8/8 truths verified (0 behavior-unverified).

### Removed by D-16 (not counted as gaps)

| Original must-have | Plan | Status |
|--------------------|------|--------|
| Profile gaps section on the Dashboard (`/api/questions?all=1`, `usePoll<Question[]>`) | 08-04 | removed by D-16 |
| `QuestionsBox` `heading`/`hint` props, saved-answer toast, separate gaps error state | 08-04 | removed by D-16 |
| `GET /api/questions?all=1` and `list_unanswered(conn, statuses)` | 08-01 | removed by D-16 |
| WR-01 finished-job gap-clearing rule | review fix a968f8f | removed by D-16 |
| 300-character gap question at 320px; demo data with more than 5 gaps | 08-04 | removed by D-16 |

Confirmed at HEAD: no `all=1` or "Profile gaps" text remains in `api/*.py` or `ui/src`. `list_unanswered(conn)` is queue-only again (db.py:530). `Dashboard.tsx` makes one poll, `/api/stats`. The wiring that D-16 says is kept is present: D-15 wording, `status_events`, `stats()` and the WR-02 backfill marker.

### Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| `api/db.py` (`status_events`, `_log_status`, `stats`, undo delete, once-only backfill) | VERIFIED | Substantive and wired from `set_status`, `fill_set`, `init_db` and `app.py` `/api/stats`. |
| `api/app.py` `/api/stats` | VERIFIED | `app.py:116-118`. |
| `ui/src/lib/dashboard.ts` and its test | VERIFIED | Imported by `StatTiles`, `SourceTable`, `Dashboard`. |
| `ui/src/pages/Dashboard.tsx`, `StatTiles.tsx`, `SourceTable.tsx` | VERIFIED | Wired in `App.tsx`. |
| `ui/src/index.css` `/* Dashboard */` block | VERIFIED | Tiles, source table, bar and note links; no inline styles in the three components. |
| `api/static` build | VERIFIED | `test_setup.py` reports "ui build: fresh". |
| `api/test_ui_smoke.py` dashboard tests and `seed_demo` | VERIFIED | `test_dashboard_page`, `_errors`, `_empty`, `_layout_320` present and passing. |

### Key Link Verification

| From | To | Status |
|------|----|--------|
| `set_status` to `status_events` | `_log_status` / undo DELETE in one transaction | WIRED |
| `fill_set` to `status_events` | `_log_status` only for `applied` | WIRED |
| `stats` to `status_events JOIN jobs` | GROUP BY source over 14 days | WIRED |
| `Dashboard.tsx` to `/api/stats` | `usePoll<Stats>('/api/stats')` | WIRED |
| `StatTiles` and `SourceTable` to `lib/dashboard.ts` | `deltaLine`, `avgDelta`, `avgText`, `COUNTS`, `LABELS`, `sourceRows` | WIRED |
| `App.tsx` to `Dashboard` | `path === '/dashboard' && <Dashboard />` | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|----------|------|--------|-----------|--------|
| StatTiles / SourceTable | `stats` | `/api/stats` to SQL over `jobs` and `status_events` | Yes | FLOWING |

### Prohibitions

| Prohibition | Enforcement | Status |
|-------------|-------------|--------|
| No worker tab moves or startup reset counted as queued (08-01, test-tier) | `test_fill_set_guard`, `test_startup_reset` assert an empty log | HELD |
| No colour for week-on-week direction (08-02, 08-03) | Dashboard CSS uses no state tokens; `deltaLine` returns glyph, word and text only | HELD |
| No chart library or new package; no inline-style bars (08-03) | No diff to `ui/package.json`, `package-lock.json` or `api/requirements.txt` since 221c827; bars are native `<progress>` with `className="bar"` | HELD |
| No submit path from the Dashboard (08-04) | The Dashboard has only a "Try loading again" button and two links | HELD |
| Apply queue wording and list unchanged (08-04) | `QuestionsBox.tsx` back at its pre-Phase-8 text (D-16); only `timesAsked` changed | HELD |

### Behavioral Spot-Checks and Test Runs (re-run at HEAD)

| Check | Result | Status |
|-------|--------|--------|
| `.venv/bin/python api/test_api.py` | ok: 76 tests | PASS |
| `.venv/bin/python api/test_autofill.py` | ok: 74 tests | PASS |
| `.venv/bin/python api/test_setup.py` | ok: 15 tests, ui build fresh | PASS |
| `.venv/bin/python api/test_ui_smoke.py` | ok: 55 tests (two runs) | PASS |
| `npm --prefix ui test` | 127 pass, 0 fail | PASS |
| `npm --prefix ui run lint` | 2 old `react(set-state-in-effect)` warnings in `App.tsx`, no errors | INFO |

The smoke runs print stray `sqlite3.OperationalError` tracebacks (`no such column: fill_reason`, `no such table: unanswered_jobs`) from background threads racing the suite's database reset. The suite still ends `ok: 55 tests`. This is test-harness noise, not a Dashboard defect.

### Probe Execution

No probes declared. Skipped.

### Requirements Coverage

| Requirement | Source Plans | Description (REQUIREMENTS.md:71) | Status | Evidence |
|-------------|--------------|----------------------------------|--------|----------|
| UI-03 | 08-01, 08-02, 08-03, 08-04 | Dashboard with weekly stats (profile gaps dropped 2026-12-17: unanswered questions stay on the Apply queue) | SATISFIED | Truths 1-8. No orphaned IDs: ROADMAP maps only UI-03 to Phase 8. |

### Anti-Patterns Found

None. No TBD/FIXME/XXX in the phase's files, no stubs, and no hardcoded empty data reaching the render path.

### Human Verification

Done 2026-12-18: the user spot-checked the Dashboard at http://localhost:8765/dashboard on the HEAD build ("I'm happy with the dashboard"). That covers layout at 1280 and 320, light and dark, delta arrows, bars and the focus ring. Nothing is outstanding.

### Known Limitations

- **WR-02 edge (not confirmed by the user).** An old database with no `status_events_backfilled` marker whose log an undo had already emptied gets one more backfill on the first start after the fix. The backfill rebuilds events from current statuses and runs once, so the effect is low. It breaks no must-have.
- The ROADMAP "Plans" list for Phase 8 still shows `[ ]` checkboxes. This is bookkeeping, not a goal gap.
- `.planning/phases/08-dashboard/08-UAT.md` has an uncommitted modification in the working tree. It is not in the covered files.

### Gaps Summary

No gaps. Every roadmap goal element and plan must-have that survives D-16 is implemented, wired and backed by passing tests. The human check is done.

---

_Verified: 2026-12-18_
_Verifier: Claude (gsd-verifier)_
