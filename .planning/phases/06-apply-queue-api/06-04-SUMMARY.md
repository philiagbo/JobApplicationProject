---
phase: 06-apply-queue-api
plan: 04
subsystem: ui
tags: [react, typescript, queue, polling, undo-toast, playwright-smoke]
requires:
  - phase: 06-apply-queue-api
    provides: GET /api/queue, POST /api/jobs/<id>/open, skip, applied, undo of skip (plans 01-02)
provides:
  - Apply queue page at /queue (Open now, Waiting, states, 320px layout)
  - ui/src/lib/queue.ts (QueueJob, splitQueue, statusLine, metaLine, actionLabel, toQueueJob, mergeQueue)
  - generic useJobActions<T> with QueueAction, focusPrefix and fromApi
  - smoke harness fakes for browser.submit and autofill.open_job
affects: [06-05]
tech-stack:
  added: []
  patterns:
    - "poll rows plus a short-lived override map (extra) and a hidden-id set, merged by mergeQueue; a fresh poll clears the overrides"
    - "one optimistic-leave, rollback and Undo-toast hook shared by the Jobs and Queue pages"
key-files:
  created:
    - ui/src/lib/queue.ts
    - ui/src/lib/queue.test.ts
    - ui/src/pages/Queue.tsx
    - ui/src/components/QueueRow.tsx
  modified:
    - ui/src/useJobActions.ts
    - ui/src/App.tsx
    - ui/src/index.css
    - api/test_ui_smoke.py
key-decisions:
  - "useJobActions generalised, not copied; Action stays 'dismiss' | 'queue' so SwipeDeck and SwipeCard are untouched"
  - "QueueJob type lives in lib/queue.ts, not api.ts"
  - "Undo's job dict is turned into a queue row by an optional fromApi option on the hook"
  - "put does not refresh the poll (see Deviations)"
requirements-completed: [QUEUE-01, QUEUE-04]
status: complete
duration: 60min
completed: 2026-11-22
commits: 0
plan_head_before: 89b2d1eb313a0d717bcb937437d3976a73acb611
plan_head_after: 89b2d1eb313a0d717bcb937437d3976a73acb611
actuals:
  tokens: 14000
  tasks: 3
  commits: 0
---

# Phase 6 Plan 04: Apply Queue Page Summary

**The /queue page polls GET /api/queue every 5 s and shows Open now then Waiting rows with their status and reason, each with Continue applying, Skip job (5 s Undo toast) and Mark as applied (inline confirm, no Undo).**

## Performance

- **Tasks:** 3 of 3
- **Files:** 4 created, 4 modified (all in the plan's files_modified)
- **Commits:** uncommitted (pending user approval); everything sits in the working tree

## Accomplishments

- `lib/queue.ts`: pure functions for grouping, status words, meta and aria labels, job-dict to row, and merging poll rows with overrides and hidden ids; 9 node tests.
- `QueueRow`: title, meta line, aria-live status block (glyph aria-hidden), inline `role="alert"` error linked by `aria-describedby`, three buttons, and the Mark as applied confirm (focus on Not yet, Escape or Not yet restores focus to Mark as applied). All text is React text nodes.
- `Queue` (128 lines): usePoll every 5 s, Continue applying with `Opening…` and focus kept on `#continue-{id}`, Skip and Mark as applied through the shared hook, loading, first-load error with Try again, stale banner, empty panel with Go to Jobs, Open-now hint when only Waiting jobs exist, toast region as on Jobs.
- `useJobActions<T>`: `QueueAction`, `focusPrefix`, `fromApi`, skip and applied texts; applied shows no toast. The Jobs page code is unchanged and its three smoke tests pass.
- `/* Apply queue */` CSS block from existing tokens only; buttons stack at 44 px below 640 px and sit on one line above.
- Smoke harness: `browser.submit` replaced by a same-thread future and `autofill.open_job` by a fake that calls `db.claim_job`, so no real browser starts. New FAULTS keys: `queue`, `open`, `open_delay`, `undo_delay`; `faulty` now also accepts a number of seconds to wait.

## Task Commits

Nothing committed (user approves every commit). Proposed messages:

1. **Task 1: queue page tracer (Continue applying)** - uncommitted (pending user approval)
   `feat(06-04): Apply queue page with Open now and Waiting rows and Continue applying`
   Files: ui/src/lib/queue.ts, ui/src/pages/Queue.tsx, ui/src/components/QueueRow.tsx, ui/src/App.tsx, api/test_ui_smoke.py
2. **Task 2: Skip with Undo, Mark as applied, shared action hook** - uncommitted (pending user approval)
   `feat(06-04): queue Skip with Undo toast and Mark as applied confirm via shared useJobActions`
   Files: ui/src/useJobActions.ts, ui/src/pages/Queue.tsx, ui/src/components/QueueRow.tsx, ui/src/lib/queue.ts, ui/src/lib/queue.test.ts, api/test_ui_smoke.py
3. **Task 3: states and layout** - uncommitted (pending user approval)
   `feat(06-04): queue loading, error, stale and empty states and Apply queue styles`
   Files: ui/src/pages/Queue.tsx, ui/src/index.css, api/test_ui_smoke.py

The three tasks were built in one working tree and overlap in files (Queue.tsx, QueueRow.tsx, queue.ts, test_ui_smoke.py), so a clean split needs `git add -p`; one combined commit is also reasonable.

## Tests

- `npm --prefix ui test`: 101 pass, 0 fail
- `npm --prefix ui run lint`: no errors; one warning in App.tsx that was there before this plan
- `npm --prefix ui run build`: ok
- `.venv/bin/python api/test_ui_smoke.py`: `ok: 38 tests` (33 before plus test_queue_page, test_queue_skip_undo, test_queue_mark_applied, test_queue_states, test_queue_layout_320)
- `.venv/bin/python api/test_api.py`: `ok: 71 tests`

## Decisions Made

- Generalised the hook and kept `Action` unchanged (UI-SPEC open item 5).
- No nav badge or tab-title count for the queue (open item 3).
- A fresh poll clears the override map; the 5 s poll is the only thing that puts a restored row in server order.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] put does not call queue.refresh()**
- **Found during:** Task 2 (test_queue_skip_undo, the 409 case)
- **Issue:** The plan has the hook's `put` refresh the poll. For a failed Skip of a job that left the queue behind the page's back, the refresh answered without that job and removed the row together with its inline error, so the error flickered or never showed.
- **Fix:** `put` only un-hides the id and stores the row as an override; the next 5 s poll reconciles. Continue applying still refreshes after success.
- **Files modified:** ui/src/pages/Queue.tsx
- **Commit:** uncommitted
- **Cost:** after Undo the job sits at the end of Waiting for up to 5 s before the poll puts it in server order.

**2. [Rule 3 - Blocking] `fromApi` option added to useJobActions**
- **Found during:** Task 2
- **Issue:** `/undo` returns a full job dict, not a queue row, and the generic hook had no way to convert it before calling `put`.
- **Fix:** optional `fromApi?: (job: Job) => T`; Queue passes `toQueueJob`. Jobs passes nothing.
- **Files modified:** ui/src/useJobActions.ts

**3. Small differences from the plan text (no behaviour change)**
- `li.job-row > div > article.queue-row` (an extra unpadded div, as JobList does) so the 200 ms collapse reaches zero height; the plan said `li > article`.
- While Continue runs, the button drops its aria-label so the accessible name is the visible `Opening…`.
- A fresh poll clears overrides by adjusting state during render (not an effect), to avoid a new set-state-in-effect lint warning.
- test_queue_page queues the fourth job after the Continue step and reloads, so the earlier "Waiting section is gone" assertion holds.

## Known Stubs

None.

## Threat Flags

None. The page only calls relative `/api/` paths; job text is rendered as React text nodes and `dangerouslySetInnerHTML` appears nowhere in ui/src (T-06-12). Mark as applied needs the inline confirm and Skip has the 5 s Undo (T-06-13). No dependencies were added (T-06-SC).

## Issues Encountered

- In the smoke script the `__main__` block rebinds the name `browser` to the Playwright browser, so the fake open uses `BrowserUnavailable` captured at import time.

## Human check (not automated)

- Look at /queue at 320 px and 1280 px with the demo data (`api/test_ui_smoke.py --serve` has no queue rows yet; queue some jobs by hand) for the two backstops the smoke test cannot judge: five open plus ten waiting rows with the toast not hiding the last buttons, and whether a long Waiting list of Strong buttons feels heavy (UI-SPEC open item 6).
- The Mark as applied text says "Its tab stays open" on Waiting rows too, as the approved copy says.

## Next Phase Readiness

Plan 05 can add the Questions box above the Open now section in `Queue.tsx`; the empty-queue condition (`data && rows.length === 0`) already assumes questions only exist for jobs in the queue.

## Self-Check: PASSED

- Files exist: ui/src/lib/queue.ts, ui/src/lib/queue.test.ts, ui/src/pages/Queue.tsx, ui/src/components/QueueRow.tsx (new); ui/src/useJobActions.ts, ui/src/App.tsx, ui/src/index.css, api/test_ui_smoke.py (modified).
- Commits: none by design (no_commit_rule); `commits: 0` is the measured count and the changes are uncommitted.
- Acceptance greps: `usePoll<QueueJob[]>('/api/queue', 5000)`, `focusPrefix: 'continue-'`, `path === '/queue' && <Queue`, `/* Apply queue */`, Queue.tsx at 128 lines (limit 200), no `dangerouslySetInnerHTML`.
- None of api/db.py, api/autofill.py, api/app.py, api/test_api.py, api/test_autofill.py was touched by this plan.
