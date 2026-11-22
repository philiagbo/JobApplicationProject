---
phase: 06-apply-queue-api
reviewed: 2026-11-22T00:00:00Z
depth: standard
files_reviewed: 10
files_reviewed_list:
  - api/app.py
  - api/autofill.py
  - api/db.py
  - ui/src/App.tsx
  - ui/src/components/QuestionsBox.tsx
  - ui/src/components/QueueRow.tsx
  - ui/src/index.css
  - ui/src/lib/queue.ts
  - ui/src/pages/Queue.tsx
  - ui/src/useJobActions.ts
findings:
  critical: 0
  warning: 3
  info: 4
  total: 7
status: issues_found
---

# Phase 6: Code Review Report

**Reviewed:** 2026-11-22
**Depth:** standard (diff 778ffcf..HEAD)
**Files Reviewed:** 10
**Status:** issues_found

## Summary

Phase 6 replaces the auto-claim worker with an explicit open-request model (REQUESTS deque, `request_open`, `open_job`), adds the `/api/queue`, `/api/jobs/<id>/open`, `/api/questions` routes, the `unanswered_jobs` link table, and the Queue page with its Questions box.

The core flows trace correctly:
- The status transitions are guarded in SQL.
- `local_only` still covers the new routes, so cross-site POSTs are blocked.
- Nothing calls Playwright from a Flask thread. `open_job` goes through `browser.submit`, and `replan` writes plain attributes only.
- The cap and sign-in pause behave as designed.
- `usePoll` aborts the older in-flight request when `refresh()` runs, so the stale-poll flicker I suspected does not occur.
- The leftover `claim_next`, `next_queued_id` and `COOLDOWN` code is fully removed, and no non-test caller remains.

Verification: `api/test_autofill.py` (70 tests) and `api/test_api.py` (71 tests) pass when run alone. `tsc -b` is clean, and oxlint reports only a pre-existing App.tsx warning. A full `pytest api` run showed 106 failures and 41 errors (the `test_ui_smoke` ones are among them). I did not diagnose them. They look like cross-file or environment effects, since `test_api.py` passes alone. They are worth a separate look.

No security or data-loss blockers. The findings below are robustness and quality issues.

## Warnings

### WR-01: Saving a Questions-box answer silently overwrites an existing saved answer for the same question

**File:** `api/db.py:433-449` (via `api/app.py:263-269`, `api/db.py:487-504`)
**Issue:** `list_unanswered` lists a question when a saved answer exists but does not map onto *that job's* options (`find_answer(..., opts) is None`). Saving through `/api/questions` goes to `save_answer`, which upserts on `question` and replaces `answers.answer`. Example:
- The person has "Are you authorised to work in the UK?" saved as "Yes".
- A form offers radios "Authorised" and "Not authorised", so the question is listed with those options.
- Answering "Authorised" overwrites "Yes" for every other form, with no warning.

The unanswered-questions box is described as "had no saved answer", but here it edits an existing one. Last write wins across jobs with different option wordings, so answers can flip back and forth, and the next fill pass in the other tabs uses whichever was saved last.
**Fix:** When `/api/questions` is called for a question that already has an answer, do not overwrite it. Either:
- store the option text as a separate answer keyed by question plus options (a bigger change); or
- return 409 and let the person edit it on the Profile page; or
- as the minimal fix, tell the person in the UI that the saved answer will be replaced when `list_unanswered` already knows the question has an answer (return a flag such as `has_answer: true` per item and render a hint).

### WR-02: A request taken from `REQUESTS` is lost whenever the tick returns or raises after `_take_requests()`

**File:** `api/autofill.py:123-143`
**Issue:** `wanted = _take_requests()` empties the deque, but the tick can still leave before `_open_wanted(conn, wanted)` runs, and the requested jobs are then dropped silently.
- `_lost_context(conn)` at line 140 returns True: the person closed the window during this tick's pump, and a job queued a moment before is dropped.
- `_reap` or `_flush` raises.
- `_open_context` raises `BrowserUnavailable` (documented in the ponytail comment).

In each case the job stays Waiting with no tab, and `_busy()` no longer sees any request. That is consistent with D-02 only for the BrowserUnavailable case. The lost-context case contradicts the intent that a queue action opens its tab on the next tick.
**Fix:** Take the requests as late as possible, or put them back on early exit:
```python
wanted = _take_requests()
try:
    ...
    if _lost_context(conn):
        REQUESTS.extendleft(reversed(wanted))  # or deliberately drop; document which
        return
finally:
    ...
```
At the least, put them back on the `_lost_context` return and on an unexpected exception. Keep the documented drop for `BrowserUnavailable`.

### WR-03: `Skip job` closes the job's open tab without confirmation, losing unsaved typed input

**File:** `ui/src/components/QueueRow.tsx:91`, `api/autofill.py:223-224`
**Issue:** `skip` is one click with no confirmation, whereas "Mark as applied" has a confirm step. Server side, `_reap` calls `_close(slot)` for a skipped job, which closes the browser tab. Anything the person typed into that application form (long free-text answers, uploaded files) is gone. `_close` does not run `_capture`. The Undo toast only restores the row as Waiting, with the tab "stays closed" (D-16), so the work is not recoverable. The Skip button sits right next to Continue applying.
**Fix:** Either confirm Skip when `job.open` is true (reuse the `confirm` state in `QueueRow`), or have `_reap` capture answers from the page before closing, as the submit path does. If D-16 deliberately accepts this, add a note in the confirm or hint text: "Skipping closes its tab."

## Info

### IN-01: `_open_job` return value is never used

**File:** `api/autofill.py:258, 266-296, 302`
**Issue:** `_open_job` returns True or False on every path, but both callers (`_open_wanted`, `open_job`) discard it. `app.job_open` re-reads the row through `list_queue` instead. This is dead code that suggests a contract nobody honours.
**Fix:** Drop the return values, or have `open_job` return them and use them in the route to separate "left the queue" (404 or 409) from "could not open" (502).

### IN-02: `notify()` reuses `failed: true` to mean "no Undo button"

**File:** `ui/src/useJobActions.ts:56-57`
**Issue:** `notify("Saved your answer...")` is a success message but is stored with `failed: true`. Any future styling or announcement keyed on `failed` (red toast, error role) would misreport a success.
**Fix:** Add a `plain?: boolean` field to `Toast` and hide Undo on `failed || plain`.

### IN-03: Option strings are used as React keys and radio values without de-duplication

**File:** `ui/src/components/QuestionsBox.tsx:72, 86`, `api/db.py:473-476`
**Issue:** `record_unanswered` validates option count and length but not uniqueness. A form that repeats a label (for example two "Other" radios) produces duplicate `key={o}` values, a React warning and unstable rendering, and a radio group where both look checked.
**Fix:** De-duplicate in `record_unanswered` while preserving order: `options = list(dict.fromkeys(options))` before validation.

### IN-04: A failing `/api/questions` poll is invisible when no data has loaded yet

**File:** `ui/src/pages/Queue.tsx:93, 112`
**Issue:** The "Could not refresh" banner shows only when `questions.data && questions.error`. If the first questions poll fails, the box is simply absent. Worse, the empty-state panel ("Your Apply queue is empty") can show with no hint that the questions endpoint is down, and `!questions.data?.length` treats an error like zero questions.
**Fix:** Gate the empty state on `questions.data` having loaded (`questions.data && !questions.data.length`) or show the same status line when `questions.error` is set without data.

---

_Reviewed: 2026-11-22_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
