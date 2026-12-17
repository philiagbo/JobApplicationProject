---
phase: 08-dashboard
plan: 02
subsystem: ui
tags: [typescript, node-test, dashboard, wording]
requires:
  - phase: 08-dashboard
    provides: GET /api/stats shape {days, this_week, last_week} (08-01)
provides:
  - ui/src/lib/dashboard.ts with Stats/Week/Metric/Delta/SourceRow types, COUNTS, LABELS, deltaLine, avgText, avgDelta, sourceRows, isEmpty
affects: [08-03, 08-04]
actuals:
  tokens: 9000
  tasks: 2
  commits: 0
key-files:
  created: [ui/src/lib/dashboard.ts, ui/src/lib/dashboard.test.ts]
  modified: []
key-decisions:
  - "Lib returns glyph, word and text only, never a colour or ok/bad flag (D-10)"
  - "avgText/avgDelta round in the UI; the API returns raw AVG (D-06)"
status: complete
requirements-completed: [UI-03]
---

# Phase 8 Plan 02: Dashboard wording lib Summary

All Dashboard wording and rules as pure, tested functions in `ui/src/lib/dashboard.ts`: delta line, average-score text and delta, per-source rows with bar scale, the empty rule, and the tile labels.

No commits were made (user override: changes left unstaged). `commits: 0` is expected. STATE.md and ROADMAP.md untouched.

## Tasks

### Task 1 (tracer): deltaLine under node --test
Files: `ui/src/lib/dashboard.ts` (new), `ui/src/lib/dashboard.test.ts` (new)
- RED: `# Error [ERR_MODULE_NOT_FOUND]: Cannot find module '.../ui/src/lib/dashboard.ts' imported from .../dashboard.test.ts` (`# pass 121`, `# fail 1`).
- GREEN: `# pass 122`, `# fail 0`; `npm --prefix ui run build` ok, `git status --porcelain -- api/static` empty.
- Proposed commit: `feat(08-02): add deltaLine and the Stats types for the dashboard`

### Task 2: avgText, avgDelta, sourceRows, isEmpty, COUNTS, LABELS
Files: `ui/src/lib/dashboard.ts`, `ui/src/lib/dashboard.test.ts`
- RED: `# SyntaxError: The requested module './dashboard.ts' does not provide an export named 'COUNTS'` (`# pass 121`, `# fail 1`).
- GREEN: `# pass 127`, `# fail 0`.
- Proposed commit: `feat(08-02): add average-score text, per-source rows, empty rule and tile labels`

## Verification

- `npm --prefix ui test`: `# pass 127`, `# fail 0`
- `npm --prefix ui run build` (tsc -b && vite build): exit 0; `git status --porcelain -- api/static` empty (bundle byte-identical, nothing imports the lib yet)
- `npm --prefix ui run lint`: exit 0, only the two pre-existing `src/App.tsx` set-state-in-effect warnings
- `ui/node_modules/.bin/oxlint -c ui/.oxlintrc.json --deny-warnings ui/src/lib/dashboard.ts ui/src/lib/dashboard.test.ts`: exit 0, no findings

## Deviations from Plan

None - plan executed exactly as written.

## Known Stubs

None.

## Threat Flags

None. T-08-05: the lib builds plain text only (no HTML); no installs, `ui/package.json` unchanged.

## Self-Check: PASSED

Both files exist (`?? ui/src/lib/dashboard.ts`, `?? ui/src/lib/dashboard.test.ts`); 127 tests pass; no commits by design.
