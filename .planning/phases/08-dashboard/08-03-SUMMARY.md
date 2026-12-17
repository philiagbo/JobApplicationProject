---
phase: 08-dashboard
plan: 03
subsystem: ui
tags: [react, dashboard, tiles, progress-bar, smoke-test]
requires:
  - phase: 08-dashboard
    provides: GET /api/stats (08-01) and ui/src/lib/dashboard.ts (08-02)
provides:
  - /dashboard page with five This week tiles, By job website table, loading/error/stale/empty states
  - smoke helpers FAULTS["stats"], backdate, poll_stats, tile, seed_dashboard
affects: [08-04]
actuals:
  tokens: 26000
  tasks: 2
  commits: 0
key-files:
  created: [ui/src/pages/Dashboard.tsx, ui/src/components/StatTiles.tsx, ui/src/components/SourceTable.tsx]
  modified: [ui/src/App.tsx, ui/src/index.css, api/test_ui_smoke.py, api/static/]
key-decisions:
  - "Table class is source-table, not sources (Settings already styles .sources as a grid)"
  - "Bars are native <progress> styled from tokens; no colour on delta lines (D-10)"
status: complete
requirements-completed: [UI-03]
---

# Phase 8 Plan 03: Dashboard stats page Summary

`/dashboard` now shows the five This week tiles (found, queued, applied, dismissed, average match score) with arrow-and-word delta lines, a By job website table with proportional `<progress>` bars, and the loading, first-load error, stale and empty states.

No commits were made (user override: changes left unstaged). `commits: 0` is expected. STATE.md and ROADMAP.md untouched. `api/static` was rebuilt and is left unstaged (old hashed bundle deleted, new one untracked); it must be committed with the source.

## Tasks

### Task 1 (tracer): five tiles from /api/stats with loading, error and stale states
Files: `ui/src/App.tsx`, `ui/src/pages/Dashboard.tsx` (new), `ui/src/components/StatTiles.tsx` (new), `ui/src/index.css`, `api/test_ui_smoke.py`, `api/static/`
- RED: `test_shell_navigation` -> `Error: element(s) not found ... waiting for get_by_role("heading", name="This week", exact=True)` (page still showed the placeholder paragraph); `test_dashboard_page` -> the same `AssertionError: Locator expected to be visible` on the `This week` heading.
- GREEN: `test_shell_navigation test_dashboard_page test_dashboard_errors` -> `ok: 3 tests`.
- Proposed commit: `feat(08-03): show the This week stat tiles on the Dashboard page`

### Task 2: By job website table, empty note, 320px layout
Files: `ui/src/components/SourceTable.tsx` (new), `ui/src/pages/Dashboard.tsx`, `ui/src/index.css`, `api/test_ui_smoke.py`, `api/static/`
- RED (before the table/link CSS existed): `test_dashboard_empty` -> `AssertionError: Go to Setup` (link under 44px tall); `test_dashboard_layout_320` -> `no_hscroll` `AssertionError` (unstyled auto-layout table with a 40-character source name).
- GREEN: `test_dashboard_page test_dashboard_empty test_dashboard_layout_320 test_shell_layout_320` -> `ok: 4 tests`.
- Proposed commit: `feat(08-03): add the By job website table with bars and the empty-dashboard note`

## Verification

- `npm --prefix ui test`: `# pass 127`, `# fail 0`
- `npm --prefix ui run lint`: exit 0, only the two pre-existing `src/App.tsx` set-state-in-effect warnings
- `npm --prefix ui run build`: ok; `api/test_setup.py test_ui_build_fresh` -> `ui build: fresh`
- `.venv/bin/python api/test_ui_smoke.py` -> `ok: 55 tests` (51 + 4 new)
- Python suite: api 76, core 82, watcher 20, gmail 51, details 55, setup 15, autofill (live browser ok); all exit 0
- Acceptance greps: no `--ok`/`--bad` in the `/* Dashboard */` block, no `style=` in the three TSX files, `Dashboard.tsx` 38 lines, `ui/package.json`, `ui/package-lock.json`, `api/requirements.txt` unchanged

## Deviations from Plan

- Task 1's `Dashboard.tsx` and `SourceTable.tsx` were written together in one pass, so the Task 2 table markup existed before Task 2's tests; the Task 2 RED above is the CSS-dependent assertions (link height, 320px scroll), which did fail before the table CSS was added. `test_dashboard_page` already included the table assertions and passed in Task 1's GREEN run.
- The 320px layout test checks the tile number box against the tile's right edge with 0.5px tolerance (sub-pixel rounding) instead of strict equality.
- The full smoke run prints a few `sqlite3.OperationalError` tracebacks from background threads of existing tests; none come from the dashboard tests (0 tracebacks when running them alone or with `test_queue_states`), the run exits 0 and ends with `ok: 55 tests`.

## Known Stubs

None.

## Threat Flags

None. T-08-06: source names and numbers are React text nodes (no `dangerouslySetInnerHTML`, no inline styles). T-08-SC: no installs.

## Proposed commits (all files currently unstaged)

1. `feat(08-03): show the This week stat tiles on the Dashboard page` - `ui/src/App.tsx`, `ui/src/pages/Dashboard.tsx`, `ui/src/components/StatTiles.tsx`, `api/test_ui_smoke.py`, `ui/src/index.css` (tiles part), `api/static/`
2. `feat(08-03): add the By job website table with bars and the empty-dashboard note` - `ui/src/components/SourceTable.tsx`, `ui/src/index.css` (table part), `api/test_ui_smoke.py`, `api/static/`

Because `index.css`, `api/test_ui_smoke.py` and `api/static/` changed in both tasks, a single combined commit is simpler: `feat(08-03): Dashboard stat tiles, per-source table and empty note`.

## Self-Check: PASSED

New files exist (`Dashboard.tsx`, `StatTiles.tsx`, `SourceTable.tsx`); 55 smoke tests, 127 UI tests and the Python suite pass; no commits by design.
