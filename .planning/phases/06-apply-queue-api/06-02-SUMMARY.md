---
phase: 06-apply-queue-api
plan: 02
subsystem: api
tags: [flask, sqlite, playwright, queue, skip, applied]
requires:
  - phase: 06-apply-queue-api
    provides: GET /api/queue, POST /api/jobs/<id>/open, _open_job, claim_job, QUEUE_STATUSES (plan 01)
provides:
  - POST /api/jobs/<id>/skip (queue statuses -> skipped, tab closed on next tick)
  - POST /api/jobs/<id>/applied (queue statuses -> applied, tab stays open)
  - undo of a skipped job -> queued (Waiting, tab not reopened)
  - 409 text "Cannot mark as applied a job that is <status>"
affects: [06-04, 06-05]
tech-stack:
  added: []
  patterns:
    - "row actions are guarded transitions in db.TRANSITIONS; autofill._reap reacts to the status change, so no new browser code"
key-files:
  created: []
  modified:
    - api/db.py
    - api/app.py
    - api/test_api.py
    - api/test_autofill.py
key-decisions:
  - "Marking applied through the API does not run answer capture (ponytail comment in app.py); the in-tab bar and the person's own Submit still capture"
  - "Undo of a skipped job is decided inside set_status (one extra read), keeping the guarded UPDATE so a race still gives 409"
requirements-completed: [QUEUE-04]
status: complete
duration: 20min
completed: 2026-11-22
commits: 0
plan_head_before: f1736c939b34f9aafa92ee03860ddb09021d98f9
plan_head_after: f1736c939b34f9aafa92ee03860ddb09021d98f9
actuals:
  tokens: 9000
  tasks: 2
  commits: 0
---

# Phase 6 Plan 02: Queue Row Actions Summary

**Skip and Mark as applied are now guarded API transitions from the Apply queue, undo of a skip returns the job as Waiting, and Continue applying's fronting, past-cap opening and error statuses are proven by live tests.**

## Performance

- **Tasks:** 2 of 2
- **Files modified:** 4 (api/db.py, api/app.py, api/test_api.py, api/test_autofill.py)
- **Commits:** uncommitted (pending user approval); the changes sit in the working tree

## Accomplishments

- `db.TRANSITIONS["skip"]` and `["applied"]` both allow `QUEUE_STATUSES` (queued, filling, ready, needs_input) and 409 from anything else; `job_action` converter widened to `any(dismiss, queue, undo, skip, applied)`.
- `set_status` turns undo of a `skipped` job into skipped -> queued (D-16); undo of an applied job stays 409. The existing `_reap` closes a skipped job's tab on the next tick and drops an applied job's slot without closing the tab, so no autofill code changed.
- The applied 409 reads "Cannot mark as applied a job that is <status>".
- Plan 01's `_open_job` and `job_open` needed no fixes: all Continue behaviours (front an open tab, reopen a just-closed one, open past the cap, 404/409/502/503) passed on first run.

## Task Commits

Nothing committed (user approves every commit). Proposed messages:

1. **Task 1: Skip drops a job from the queue and closes its tab** - uncommitted (pending user approval)
   `feat(06-02): add skip and applied queue transitions`
   Files: api/db.py, api/app.py, api/test_autofill.py
2. **Task 2: undo of a skip, Mark as applied, Continue and open errors** - uncommitted (pending user approval)
   `test(06-02): cover undo of skip, mark as applied, Continue past cap and open errors`
   Files: api/db.py, api/app.py, api/test_api.py, api/test_autofill.py

Note: files overlap between the tasks in the working tree; a single combined commit (`feat(06-02): queue row actions skip, applied and undo of skip`) is also reasonable.

## Tests

- `api/test_api.py`: `ok: 67 tests` (added `test_skip_applied_undo`; `test_unknown_job_404` and `test_local_only_guard` extended)
- `api/test_autofill.py`: `ok: 66 tests`, `live browser: ok` (added `test_skip_closes_tab`, `test_mark_applied_keeps_tab`, `test_continue_opens_past_cap`, `test_continue_fronts_open_tab`, `test_open_errors`)
- `test_core` 82, `test_watcher` 18, `test_gmail` 51, `test_details` 55: all pass
- Every live test asserts `COUNTS["POST /post"] == 0` where it drives a form; nothing clicks Submit.

## Decisions Made

- API-marked applied skips answer capture; documented with a `ponytail:` comment above `job_action`.

## Deviations from Plan

None - plan executed as written.

## Known Stubs

None.

## Threat Flags

None. `/skip`, `/applied` and `/open` sit behind the existing `local_only` guard; `test_local_only_guard` asserts 403 for a foreign Origin on `/open` and `/skip` (T-06-17).

## Issues Encountered

None.

## Next Phase Readiness

Plan 04's queue page can call `POST /api/jobs/<id>/<skip|applied|undo|open>` and show the 409 text as-is.

## Self-Check: PASSED

- Files exist: api/db.py, api/app.py, api/test_api.py, api/test_autofill.py (modified in the working tree).
- Commits: none by design (no_commit_rule); `commits: 0` is the measured count.
- Acceptance greps: `"skip": (QUEUE_STATUSES, "skipped")`, `"applied": (QUEUE_STATUSES, "applied")`, `any(dismiss, queue, undo, skip, applied)`, `mark as applied` in db.py, and a `ponytail:` comment above `job_action` are all present; all five live tests and `test_skip_applied_undo` exist.
