---
phase: 06-apply-queue-api
plan: 01
subsystem: api
tags: [flask, sqlite, playwright, autofill, queue]
requires:
  - phase: 05-autofill-worker
    provides: autofill tick, slots, browser thread, fill statuses
provides:
  - GET /api/queue (db.list_queue)
  - POST /api/jobs/<id>/open (Continue applying)
  - request-driven tab opening (REQUESTS, request_open, _open_wanted, _open_job, open_job)
  - db.QUEUE_STATUSES, db.claim_job
affects: [06-02, 06-03, 06-04, 06-05]
tech-stack:
  added: []
  patterns:
    - "open is derived from status alone (queued = Waiting, any fill status = tab opened)"
    - "tabs open only for ids named by a queue request or a Continue click, never by reading the queue"
key-files:
  created: []
  modified:
    - api/db.py
    - api/autofill.py
    - api/app.py
    - api/test_api.py
    - api/test_autofill.py
key-decisions:
  - "No new status: queued means Waiting, filling/ready/needs_input mean a tab was opened"
  - "A D-01 request taken by a tick that cannot launch the browser is dropped; Continue applying is the retry"
  - "Cooldown, claim_next and next_queued_id removed; a freed slot, closed tab, closed window or restart opens nothing"
patterns-established:
  - "REQUESTS deque drained by the tick after the sign-in check, so a paused tick keeps requests"
requirements-completed: [QUEUE-01]
status: complete
duration: 40min
completed: 2026-11-22
commits: 0
plan_head_before: 778ffcfda6c661a61c659caac05668cf7b14d1d4
plan_head_after: 778ffcfda6c661a61c659caac05668cf7b14d1d4
actuals:
  tokens: 36000
  tasks: 2
  commits: 0
---

# Phase 6 Plan 01: Apply Queue API Summary

**GET /api/queue lists the Apply queue from the database alone, POST /api/jobs/<id>/open opens a job's tab on the browser thread, and autofill now opens tabs only for fresh queue actions (up to the cap) or Continue clicks.**

## Performance

- **Tasks:** 2 of 2
- **Files modified:** 5 (api/db.py, api/autofill.py, api/app.py, api/test_api.py, api/test_autofill.py)
- **Commits:** uncommitted (pending user approval); the changes sit in the working tree

## Accomplishments

- `db.list_queue` returns `{id, title, company, location, status, reason, open}` for queued/filling/ready/needs_input jobs ordered by `status_changed_at, id`; `open` is `status != "queued"`, so the queue survives a restart (`reset_fill` makes everything Waiting).
- `db.claim_job` is one guarded UPDATE from any queue status to `filling`; a job that was undone or skipped meanwhile is never opened.
- `autofill.request_open` appends to `REQUESTS` and wakes the thread; the tick takes requests only after the sign-in check, so a request made while the Google sign-in window is open waits and opens once it closes (D-01).
- `_open_wanted` respects the cap (D-06): extra jobs stay Waiting and are never retried; `_busy()` no longer reads the database, so a queued job alone keeps nothing awake (D-04).
- `open_job` (Continue applying, D-05/D-07) fronts an existing tab or claims and opens one, with no cap check; the route returns 404/409/502/503 with `{"error": ...}`.
- Cooldown (`COOLDOWN`, `_cooling`, `REQUEUE_COOLDOWN_SECONDS`), `_start`, `claim_next` and `next_queued_id` are gone (D-02, D-03).

## Task Commits

Nothing committed (user approves every commit). Proposed per-task messages:

1. **Task 1: GET /api/queue and Continue applying** - uncommitted (pending user approval)
   `feat(06-01): add GET /api/queue and Continue applying open route`
   Files: api/db.py, api/autofill.py, api/app.py, api/test_api.py, api/test_autofill.py
2. **Task 2: tabs open only on request** - uncommitted (pending user approval)
   `feat(06-01): open tabs only on queue request or Continue, drop cooldown and auto-claim`
   Files: api/autofill.py, api/db.py, api/app.py, api/test_autofill.py

Note: the working tree holds both tasks together. The files overlap, so a clean split needs `git add -p`; a single combined commit is also reasonable.

## Tests

- `api/test_api.py`: `ok: 66 tests` (added `test_queue_list`, `test_queue_survives_restart`)
- `api/test_autofill.py`: `ok: 61 tests`, `live browser: ok` (added `test_claim_job_guard`, `test_tracer_continue_opens_tab`, `test_queue_opens_tab`, `test_cap_waiting`, `test_tab_close_stays_waiting`, `test_window_close_stays_waiting`; removed `test_claim_order_and_atomic`; rewrote the Phase 5 tests listed in the plan)
- `test_core`, `test_watcher`, `test_gmail`, `test_details`: all pass
- Every live test keeps `COUNTS["POST /post"] == 0` where it asserted it; nothing in this plan clicks Submit.

## Decisions Made

- No new status; `open` derives from `status` (RESEARCH Pattern 1).
- Recorded D-01 boundary: when Edge/Chrome cannot start, the requests the failing tick took are dropped, the job stays queued and one "Autofill paused" warning is logged; Continue applying is the retry.

## Deviations from Plan

### Auto-fixed Issues

**1. [Ordering] claim_next and next_queued_id deleted in Task 1 instead of Task 2**
- **Found during:** Task 1 (db.py edit)
- **Issue:** The plan says keep them until Task 2. Both tasks were done in one working tree with no intermediate commit, so the intermediate state was never run.
- **Fix:** Removed them with the rest of the old claiming code; the final state matches the plan.
- **Files modified:** api/db.py
- **Commit:** uncommitted

Otherwise the plan was executed as written. `test_cap_waiting` sets the cap before queueing (requests, not scores, now decide who opens), and `test_idle_never_starts_browser`/`test_startup_reset` gained the no-launch assertions from the plan.

## Known Stubs

None.

## Threat Flags

None. The new `POST /api/jobs/<id>/open` and `GET /api/queue` sit behind the existing `local_only` guard; Plan 02 extends `test_local_only_guard` for them (T-06-01).

## Issues Encountered

None.

## Next Phase Readiness

Plan 02 can build row actions (Continue fronting and past-cap opening, Skip, Mark as applied) on `list_queue`, `claim_job`, `_open_job` and the `/api/jobs/<id>/open` route.

## Self-Check: PASSED

- Files exist: api/db.py, api/autofill.py, api/app.py, api/test_api.py, api/test_autofill.py (all modified in the working tree).
- Commits: none made by design (no_commit_rule); `commits: 0` is the measured count and the changes are uncommitted.
- Acceptance greps: no `COOLDOWN|_cooling|REQUEUE_COOLDOWN_SECONDS|claim_next|next_queued_id|def _start(` in autofill.py, db.py or test_autofill.py; no `autofill.WAKE.set()` in app.py; `_take_requests` comes after the sign-in check in `tick`.
