---
phase: 08-dashboard
plan: 04
subsystem: ui
tags: [react, dashboard, profile-gaps, questions-box, smoke-test]
requires:
  - phase: 08-dashboard
    provides: GET /api/questions?all=1 (08-01), Dashboard page and stats half (08-03)
provides:
  - Profile gaps box on /dashboard (all-time unanswered questions, top 5, Show 5 more, inline answer, saved-answer toast)
  - QuestionsBox heading/hint props with the Queue strings as defaults
  - "Asked in n application(s)" wording on both pages
  - Populated Dashboard in the --serve demo
affects: []
actuals:
  tokens: 14000
  tasks: 3
  commits: 0
plan_head_before: 221c827
status: complete
key-files:
  modified: [ui/src/components/QuestionsBox.tsx, ui/src/pages/Dashboard.tsx, ui/src/lib/queue.ts, ui/src/lib/queue.test.ts, api/test_ui_smoke.py, api/static/]
key-decisions:
  - "No id prop on QuestionsBox: h2#questions stays (Phase 7 deep link /queue#questions)"
  - "Gaps poll has no stale banner; stats are not refreshed after a save"
  - "Dashboard toast has no Undo and its own wording"
requirements-completed: [UI-03]
---

# Phase 8 Plan 04: Profile gaps Summary

The Dashboard now shows a Profile gaps section after the stats. It lists every unanswered question any job ever asked, most-asked first. It reuses `QuestionsBox` through new `heading` and `hint` props, so the Apply queue is unchanged.

No commits were made (user override). `commits: 0` is expected. STATE.md and ROADMAP.md are untouched. `api/static` was rebuilt and is left unstaged.

## Tasks

### Task 1 (tracer): Profile gaps on /dashboard
Files: `ui/src/components/QuestionsBox.tsx`, `ui/src/pages/Dashboard.tsx`, `api/test_ui_smoke.py`, `api/static/`
- RED: `test_dashboard_gaps` -> `Expect "to_be_visible" ... waiting for get_by_role("heading", name="Profile gaps (7)", exact=True)`.
- GREEN: `test_dashboard_gaps test_queue_answer test_dashboard_page` -> `ok: 3 tests`.
- `QuestionsBox` takes optional `heading` and `hint` (defaults `QUEUE_HEADING` and `QUEUE_HINT`, the old Queue text verbatim). `Dashboard.tsx` adds an independent `usePoll<Question[]>('/api/questions?all=1')`, its own load-error block with "Try loading again", the box, and a toast region (UndoToast without `onUndo`, so text only). The box sits outside the stats `aria-busy` div, so neither failure hides the other.
- Proposed commit: `feat(08-04): show Profile gaps on the Dashboard through the Questions box`

### Task 2: "Asked in" wording (D-15)
Files: `ui/src/lib/queue.ts`, `ui/src/lib/queue.test.ts`, `api/test_ui_smoke.py`, `api/static/`
- RED: `not ok 56 - timesAsked says application once and applications otherwise` (`expected: 'Asked in 1 application'`, `actual: 'Asked on 1 application'`), `# pass 126 # fail 1`.
- GREEN: `# pass 127 # fail 0`; `test_queue_answer test_dashboard_gaps test_queue_questions_rules` -> `ok: 3 tests`.
- Proposed commit: `feat(08-04): say "Asked in n applications" on the Dashboard and the Apply queue`

### Task 3: Populated --serve demo and phase gate
Files: `api/test_ui_smoke.py`
- `seed_demo` now queues 12 demo jobs through `db.set_status` (real status events), applies 4 (scores 55 to 90), skips 1, dismisses 6, moves six jobs to 9 days ago and one to 20 days ago, and records 8 gaps (licence on 4 jobs, notice on 2, one 300-character question, five singles).
- Check: the plan's demo assertion printed `demo ok` (8 gaps).
- Proposed commit: `test(08-04): give the --serve demo real Dashboard numbers and profile gaps`

Because `api/test_ui_smoke.py` and `api/static/` changed in all three tasks, one combined commit is simpler: `feat(08-04): Profile gaps on the Dashboard and "Asked in" wording`.

## Verification

- `npm --prefix ui test`: `# pass 127`, `# fail 0`
- `npm --prefix ui run lint`: exit 0, only the two pre-existing `src/App.tsx` warnings
- `npm --prefix ui run build`: ok
- `api/test_ui_smoke.py`: `ok: 56 tests`
- Python: api 76, core 82, watcher 20, gmail 51, details 55, setup 15 (`ui build: fresh`), autofill 74 plus `live browser: ok`; all exit 0
- `ui/package.json`, `ui/package-lock.json`, `api/requirements.txt` unchanged; `Dashboard.tsx` 67 lines, `QuestionsBox.tsx` 110 lines

## Deviations from Plan

None. The plan executed as written. The smoke test's first run after implementation passed without a code fix.

## Pending human check

Not done by the executor. Run `.venv/bin/python api/test_ui_smoke.py --serve` and open `http://localhost:8765/dashboard` at 1280 px and 320 px, light and dark, in Chrome or Edge (and Firefox if installed). Check: five tiles in a row at 1280, 2 by 2 plus a full-width Average match score at 320; grey delta lines with arrows; progress bars with a muted fill on a lighter track (research A3); Tab alone reaches the Profile gaps controls with a visible focus ring; saving an answer shows the toast while focus stays on the next question.

## Known Stubs

None.

## Threat Flags

None. T-08-08: question text and options render as React text only. T-08-09/10: the save uses the unchanged `POST /api/questions` and the Dashboard adds no submit path. T-08-SC: no installs.

## Self-Check: PASSED

Changed files exist, all suites pass, no commits by design.
