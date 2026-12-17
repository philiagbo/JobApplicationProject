---
phase: 08-dashboard
plan: 01
subsystem: api
tags: [sqlite, flask, stats, status-events]
requires:
  - phase: 07-setup
    provides: stable db.py status transitions and queue statuses
provides:
  - status_events table logged inside the status-write transactions
  - GET /api/stats as {days, this_week, last_week} with per-source counts and avg_score
  - GET /api/questions?all=1 (all-time profile gaps)
  - db.list_unanswered(conn, statuses)
affects: [08-02, 08-03, 08-04]
actuals:
  tokens: 21000
  tasks: 3
  commits: 0
plan_head_before: 221c82780b3ad32c35d811e58ed72ca08109e3da
plan_head_after: 221c82780b3ad32c35d811e58ed72ca08109e3da
tech-stack:
  added: []
  patterns: ["event rows copied from jobs inside the same `with conn:` as the guarded UPDATE"]
key-files:
  created: []
  modified: [api/db.py, api/app.py, api/test_api.py, api/test_autofill.py]
key-decisions:
  - "Undo deletes the newest event whose status is in the `allowed` tuple, in the same transaction (no pre-read)"
  - "Backfill counts a job left filling/ready/needs_input as one queued event (user-approved deviation from D-03, 2026-12-17)"
  - "avg_score returned raw (AVG); rounding is the UI's job"
status: complete
requirements-completed: [UI-03]
---

# Phase 8 Plan 01: Dashboard data layer Summary

A `status_events` log written atomically with every dismiss, queue, skip and applied (undo deletes its own event, the worker only logs `applied`), a once-only backfill, a two-week `/api/stats` with per-source counts and average applied score, and `/api/questions?all=1` for all-time profile gaps.

No commits were made (user override: changes left unstaged). `commits: 0` in the frontmatter is therefore expected, not a missing-commit error.

## Tasks

### Task 1 (tracer): dismiss writes one event and /api/stats counts it
Files: `api/db.py`, `api/test_api.py`
- `status_events` table (with the ponytail no-index note), `_log_status`, event INSERT in `set_status`, new `stats()` (`STAT_STATUSES`, `WEEK`), old two-line ponytail removed.
- Tests: `test_status_events_logged`, `test_stats_two_weeks` (new); `test_stats_found_window`, `test_stats_status_counts`, and the `test_skip_applied_undo` stats line rewritten.
- RED: `.venv/bin/python api/test_api.py` -> `KeyError: 'this_week'` (test_skip_applied_undo, old flat stats shape).
- GREEN: `ok: 73 tests`.
- Proposed commit: `feat(08-01): log status changes in status_events and report two-week stats`

### Task 2: undo removes its event, worker logs applied, one-time backfill
Files: `api/db.py`, `api/test_api.py`, `api/test_autofill.py`
- `set_status` undo branch deletes the latest event with status in `allowed`; `fill_set` logs only when writing `applied`; `claim_job` and `reset_fill` untouched; `init_db` backfill (empty log only).
- Tests: `test_status_events_undo`, `test_status_events_backfill`, `events()` helper plus no-event / one-applied-event assertions in `test_fill_set_guard` and `test_startup_reset`.
- RED: `test_api.py` -> `AssertionError` at `assert events(o) == [] and ...` (test_status_events_undo); `test_autofill.py test_fill_set_guard test_startup_reset` -> `AssertionError` at `assert events(job_id) == [("applied", job["status_changed_at"])]`.
- GREEN: `ok: 75 tests`; `ok: 2 tests in 0.0 s`.
- Proposed commit: `feat(08-01): undo removes its status event, log worker applied, backfill history once`

### Task 3: all-time profile gaps
Files: `api/db.py`, `api/app.py`, `api/test_api.py`
- `list_unanswered(conn, statuses=QUEUE_STATUSES)` with a per-call `find_answer` memo and the Pitfall 7 ponytail; `unanswered_jobs` comment updated; `questions_list` passes `db.STATUSES` only for the literal `?all=1`.
- Test: `test_questions_all` (includes `?all=0`/`?all=yes` fallback, answering via POST, and 403 on a foreign Origin for `/api/stats` and `/api/questions?all=1`).
- RED: `AssertionError` on the `?all=1` list (got times_seen 1 only, queue list returned).
- GREEN: `ok: 76 tests`.
- Proposed commit: `feat(08-01): add all-time unanswered questions via /api/questions?all=1`

## Verification

Command: `for t in api core watcher gmail details setup autofill; do .venv/bin/python api/test_$t.py || break; done` (from the project root)
Result: all pass. api 76, core 82, watcher 20, gmail 51, details 55, setup 15, autofill 74 (118.8 s, live browser ok). The `RuntimeError: tab failed` traceback in the autofill output is an intentionally logged failure from an existing test; the run exited 0.

## Deviations from Plan

None for the plan's intent. Notes:
- The Task 1 `stats()` was first written with a stray duplicate dict line and cleaned before the first test run (not a behaviour change).
- Acceptance greps checked by reading the final code: `CREATE TABLE IF NOT EXISTS status_events`, `_log_status`, `FROM status_events e`, `NOT EXISTS (SELECT 1 FROM status_events)`, `statuses: Tuple[str, ...] = QUEUE_STATUSES`, `08 D-07`, and the `db.STATUSES if request.args.get("all") == "1" else db.QUEUE_STATUSES` line are present; `counts use current status` and `prune them if the table ever matters` are gone.

## Known Stubs

None.

## Threat Flags

None. T-08-01 to T-08-04 mitigations are in place: `?all` compared only with `"1"`, SQL built from constants with bound values, events written in the same transaction and only on `rowcount == 1`, foreign Origin gets 403 (tested), `find_answer` memoised.

## Files changed (all unstaged)

- `api/db.py`, `api/app.py`, `api/test_api.py` (71 to 76 tests), `api/test_autofill.py`

## Self-Check: PASSED

Files exist and are modified in the working tree; full Python suite passes; no commits made by design.
