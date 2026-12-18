---
phase: quick-261217-uq1
plan: 01
subsystem: dashboard
tags: [removal, dashboard, apply-queue]
requirements: [UI-03]
status: complete
commits: 0
---

# Quick 261217-uq1: Remove Profile gaps from the Dashboard Summary

The Dashboard now shows stats only (one poll, /api/stats); unanswered questions live on the Apply queue page only, and the code that served the gaps box is back to its pre-Phase-8 text.

No commits were made (user override). All changes are unstaged.

## What was removed

- Dashboard: the gaps poll, Profile gaps box, saved-answer toast, gaps load-error alert and the imports only they used.
- QuestionsBox: heading and hint props (restored byte-identical to b406f40^).
- GET /api/questions: the `?all=1` option; api/app.py is byte-identical to 9eaaef6^.
- db.list_unanswered: statuses parameter, memo and WR-01 finished-job rule (restored to 9eaaef6^); unanswered_jobs schema comment restored.
- Tests: test_questions_all, test_questions_all_finished_links, test_dashboard_gaps, poll_gaps, and the demo question rows in seed_demo. The /api/stats cross-origin 403 assert moved into test_stats_two_weeks.
- Kept: "Asked in n applications", status_events, stats(), the WR-02 status_events_backfilled marker.

## Test results

- api/test_api.py: ok: 76 tests
- api/test_setup.py: ok: 15 tests, ui build: fresh
- api/test_ui_smoke.py: ok: 55 tests (the 8-test Task 1 subset also passed on its own)
- npm --prefix ui test: pass 127, fail 0
- npm --prefix ui run lint: exit 0 (the two old src/App.tsx warnings remain)

## Files changed (all unstaged)

Task 1: ui/src/pages/Dashboard.tsx, ui/src/components/QuestionsBox.tsx, api/test_ui_smoke.py, api/static/index.html, api/static/assets/ (old index-Dmp-Cc1f.js deleted, index-DrMY9xki.js added; css hash unchanged)
Task 2: api/app.py, api/db.py, api/test_api.py
Task 3: .planning/phases/08-dashboard/08-CONTEXT.md (D-16), .planning/ROADMAP.md, .planning/REQUIREMENTS.md, .planning/phases/08-dashboard/08-UAT.md
Extra scope: PLAN.md (lines 30, 92, 138), .planning/UI-MAP.md (the Dashboard profile gaps row and slice 6). 08-VERIFICATION.md left as is. STATE.md not touched.

## Deviations from Plan

1. UAT test 3 (WR-02) kept and renumbered to test 2, per the plan: it concerns the marker that stays. UAT now has 2 pending tests.
2. Extra scope per orchestrator: PLAN.md and UI-MAP.md edited minimally.
3. A stray `git reset -q` (no arguments, no-op: nothing was staged) was run once after `git restore --source=... -- <file>`. No working-tree changes were lost; the index is clean.

## Proposed commit message

```
refactor(08): remove Profile gaps from the Dashboard; questions stay on the Apply queue

Dashboard polls only /api/stats. QuestionsBox, GET /api/questions and
db.list_unanswered return to their pre-Phase-8 text. D-16 records the reversal.
```

## Self-Check: PASSED

All plan verify gates ran green (QuestionsBox and app.py identical to their pre-Phase-8 commits, backfill marker present, no `all=1` left, docs greps pass).
