---
phase: 05-autofill-worker
plan: 01
subsystem: api
tags: [playwright, flask, sqlite, threading, autofill]

requires:
  - phase: 04-job-details
    provides: browser.submit single browser thread, launch_headless channel loop, BrowserUnavailable memo
provides:
  - autofill thread that only submits tick tasks to the one browser thread (FILL-01)
  - visible persistent Edge/Chrome window on api/data/browser-profile, one tab per job
  - autofill_tabs setting (1-10, default 5) read every tick (FILL-04)
  - race-free claim_next, guarded fill_set, reset_fill, jobs.fill_reason
  - autofill.js page script (scan, mark, sig) and plan_field for profile fields
affects: [05-02, 05-03, 05-04, 05-05, 06-apply-queue-ui]

actuals:
  tokens: 12900
  tasks: 3
  commits: 3
plan_head_before: 8da317b9919333481832f7386e5eb506d71859be
plan_head_after: a95c31b51d9c8c54e4b8a5fc40931d33f8f6e2a1

tech-stack:
  added: []
  patterns:
    - "Scheduler thread submits short tick(pw) tasks; all Playwright state lives on the browser thread"
    - "Guarded UPDATEs (claim_next, fill_set) so a worker never resurrects a skipped or undone job"
    - "Page signature = [structure, empties]; emptiness-only change re-plans without filling"

key-files:
  created: [api/autofill.py, api/autofill.js, api/test_autofill.py]
  modified: [api/db.py, api/browser.py, api/app.py]

key-decisions:
  - "launch_visible shares one _launch channel loop with launch_headless, so the not-installed memo and messages are unchanged"
  - "Cooldown (10 min) is in memory only; a restart resets jobs to queued anyway (D-27)"
  - "A failed tab open puts the job on the cooldown before the write back, so the thread never re-claims it in a loop"
  - "slot.empties is re-read after a full pass, so only the person's edits count as emptiness changes"

patterns-established:
  - "Event handlers on the context only record flags; Playwright calls happen in tick"
  - "Live tests share one headless persistent context and reset slots/pages in fresh()"

requirements-completed: [FILL-01, FILL-04]

duration: 40min
completed: 2026-11-21
status: complete
---

# Phase 5 Plan 01: Autofill Worker Spine Summary

**A queued job's company form is opened in a visible Edge/Chrome tab on a dedicated profile and filled from the profile by an autofill thread that only queues ticks to the single browser thread, with a live 1-10 tab cap, race-free claims, restart reset and closed-tab handling.**

## Performance

- **Duration:** about 40 min
- **Completed:** 2026-11-21
- **Tasks:** 3
- **Files modified:** 6 (3 new)

## Accomplishments

- End-to-end slice: queue a job, the window opens, First/Last name, email and phone are filled, `GET /api/jobs?status=ready` lists it with `fill_reason ""`. Nothing is submitted (POST counter stays 0).
- Cap, claiming and restart rules: `autofill_tabs` validated 1-10 and read each tick; claims go score DESC then id ASC; `reset_fill` on start puts filling/ready/needs_input back to queued without touching `status_changed_at`.
- Lifecycle: closed tab or window requeues on a 10 minute cooldown; skipped or applied elsewhere frees the slot (tab closed only when not finished); a missing browser pauses the worker with every job still queued; a person's clears are remembered per question and never refilled.

## Task Commits

1. **Task 1: tracer, queued job filled and ready on the one browser thread** - `9df197b` (feat)
2. **Task 2: autofill thread, tab cap setting, claiming, restart reset, queue wake-up** - `0f81db2` (feat)
3. **Task 3: tab and window lifecycle, person edits, browser-unavailable pause** - `a95c31b` (feat)

**Plan metadata:** committed separately (docs).

## Files Created/Modified

- `api/autofill.py` - scheduler thread, tick, slots, fill pass, plan_field, cooldown, reap
- `api/autofill.js` - init script: scan with data-jh tagging, outline marking, page signature
- `api/browser.py` - `_launch` channel loop shared by `launch_headless` and new `launch_visible`
- `api/db.py` - autofill_tabs, fill_reason column, next_queued_id, claim_next, fill_set, reset_fill, range check
- `api/app.py` - `autofill.WAKE.set()` on queue, `autofill.start()` in `__main__`
- `api/test_autofill.py` - fixture server with POST counter, live harness, 17 tests

## Decisions Made

See key-decisions. The plan was followed as specified apart from the deviations below.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Emptiness stored before fills hid a person's clear**
- **Found during:** Task 3 (design of test_person_edit_updates_status)
- **Issue:** `slot.empties` was the pre-fill reading; if the person's clear brought the page back to that reading, no re-plan ran and the outline and status stayed stale. It also caused one needless emptiness-only pass after every fill.
- **Fix:** `_step` re-reads the emptiness part of the signature after a full pass; the structure part is left alone so new fields still trigger a full pass.
- **Files modified:** api/autofill.py
- **Commit:** a95c31b

**2. [Rule 2 - Missing critical] Closed window undetected when no tab is live**
- **Found during:** Task 3
- **Issue:** Playwright delivers close events only inside a call, and the pump needs a live page. With every tab closed and the context gone, the close flag might never be set.
- **Fix:** with no live page the tick calls `ctx.cookies()`; an Error marks the context lost, and a post-pump `_lost_context` check skips claiming on a dead window.
- **Files modified:** api/autofill.py
- **Commit:** a95c31b

### Other notes

- `reset_fill`, the `autofill_tabs` range check and `AUTOFILL_TABS_MAX` were written with Task 1's db changes (same file, same commit) instead of Task 2; their tests are in Task 2.
- Tasks 2 and 3 are `tdd="true"` inside an `execute` plan: tests were written first and run red (missing `WAKE`/`start`; lifecycle timeouts) but each task is one commit, not separate test and feat commits, so no per-task RED commit exists.
- Verify output went to the scratchpad instead of `/tmp/jh-autofill-*.out`.

## Issues Encountered

- Lifecycle tests first failed because the fixture form needs a saved profile to reach `ready`; fixed in the tests (`save_profile()`).

## Verification

- `test_autofill.py`: `ok: 17 tests in 13.2 s`, `live browser: ok` (three consecutive runs, no flake)
- `test_details.py` ok: 55, `test_api.py` ok: 64, `test_watcher.py` ok: 18, `test_core.py` ok: 81, `test_gmail.py` ok: 51
- All acceptance greps pass (no page calls in browser.py, no user-agent or launch args, autofill.py never starts Playwright)

## Known Stubs

None. Select, file, radio, checkbox and widget fields are deliberately out of this plan (05-02).

## Threat Flags

None beyond the plan's threat model (T-05-01 residual redirect risk accepted as documented).

## Next Phase Readiness

05-02 can widen `plan_field` and the scan through `eligible`/`isEmpty`; 05-04 adds listeners and the page binding to `autofill.js` and the `_flush` step in `tick`.

## Self-Check: PASSED

- Files: api/autofill.py, api/autofill.js, api/test_autofill.py found
- Commits: 9df197b, 0f81db2, a95c31b found
