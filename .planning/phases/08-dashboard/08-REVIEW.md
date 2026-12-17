---
phase: 08-dashboard
reviewed: 2026-12-17T00:00:00Z
depth: standard
files_reviewed: 15
files_reviewed_list:
  - api/app.py
  - api/db.py
  - api/test_api.py
  - api/test_autofill.py
  - api/test_ui_smoke.py
  - ui/src/App.tsx
  - ui/src/components/QuestionsBox.tsx
  - ui/src/components/SourceTable.tsx
  - ui/src/components/StatTiles.tsx
  - ui/src/index.css
  - ui/src/lib/dashboard.test.ts
  - ui/src/lib/dashboard.ts
  - ui/src/lib/queue.test.ts
  - ui/src/lib/queue.ts
  - ui/src/pages/Dashboard.tsx
findings:
  critical: 0
  warning: 2
  info: 3
  total: 5
status: issues_found
---

# Phase 8: Code Review Report

**Reviewed:** 2026-12-17
**Depth:** standard
**Files Reviewed:** 15
**Status:** issues_found

## Summary

Reviewed the phase 8 diff (`221c827..HEAD`). The status event log, the two-week `stats()`, the undo handling, the `?all=1` questions listing and the Dashboard components are correct on the paths I traced. I traced:

- Undo from dismissed, from queued and from skipped.
- The `fill_set` applied logging, and that tab moves and `reset_fill` log nothing.
- Window boundaries in the SQL.
- The `%`-formatting of the SQL strings.
- Python 3.9 compatibility.

`api/test_api.py` and `api/test_setup.py` pass (91 tests), which also confirms the built `api/static` is current. No security issues. `?all=1` is parsed strictly, the SQL uses placeholders, and the Origin check is covered by a test. The two warnings are about the all-time profile gaps list and the "once" backfill guard.

## Warnings

### WR-01: A profile gap can be unclearable, and answering it can flip other jobs' links back to unanswered

**File:** `api/db.py:528-541` (with `api/app.py:284`)
**Issue:** With `?all=1`, links from finished jobs (applied, skipped, dismissed) never leave the list. A link counts as answered only if the saved answer maps onto that job's own option set (`core.find_answer` returns `None` when `options` is set and `map_option` finds nothing). If the same question was seen with two different option sets, for example `["Yes","No"]` and `["Yes, I need sponsorship","No"]`, one saved answer cannot satisfy both.
- The Dashboard box shows the options of the most recent missing link (`latest[1]`).
- The person answers, and the other job's link stays missing, so the question reappears with the other options.
- Answering again upserts the same `answers` row (same normalised question) and may un-answer the first set.

On the Apply queue this self-heals when jobs leave the queue. On the Dashboard it never does, so the person gets a "Profile gaps" row they can never clear. The code carries a `ponytail:` note for this, but it is a user-visible defect that never goes away, not a mere performance ceiling.

**Fix:** Apply the upgrade the comment names. For links from jobs outside `QUEUE_STATUSES`, count the link as answered once any non-empty saved answer matches the question text, ignoring options:
```python
def _missing(conn_answers, q, opts, queued):
    hit = core.find_answer(q, conn_answers, opts if queued else None)
    return hit is None
```
Pass `queued = r["status"] in QUEUE_STATUSES`, which means also selecting `j.status`. Include `queued` in the memo key.

### WR-02: The one-time backfill guard is "log is empty", which can re-fire

**File:** `api/db.py:120-125`
**Issue:** The backfill runs on every `init_db` and is guarded only by `NOT EXISTS (SELECT 1 FROM status_events)`. The log can become empty again after the one-time import. The undo path deletes events, so undoing a backfilled `skipped` job, which has only its `skipped` event, back to `queued` removes the only row. On the next start the backfill re-fires and inserts a fresh `queued` event for it, with `at = status_changed_at`, which undo just set to now. The job is counted as "Added to queue" this week although it was queued long ago. The same happens for any other job in a non-`new` status with no log rows.

**Fix:** Use a durable marker instead of emptiness. Run the INSERT only if `settings` has no `status_events_backfilled` key, then set that key in the same transaction:
```python
if conn.execute("SELECT 1 FROM settings WHERE key = 'status_events_backfilled'").fetchone() is None:
    conn.execute("INSERT INTO status_events ... (same SELECT, minus the NOT EXISTS)")
    conn.execute("INSERT INTO settings (key, value) VALUES ('status_events_backfilled', '1')")
```
Check that `get_settings` ignores unknown keys, or use a table that cannot leak into the settings API.

## Info

### IN-01: A failed refresh of the profile gaps is silent when data is already shown

**File:** `ui/src/pages/Dashboard.tsx:45-50`
**Issue:** Stats show "Could not refresh. Showing the last numbers" when a poll fails after data loaded. Gaps only show an error when `!gaps.data && gaps.error`, so a later failed poll shows stale gaps with no hint. The two sections behave differently.
**Fix:** Either accept it, since the gaps change rarely, or show the same stale notice when `gaps.data && gaps.error`.

### IN-02: "Asked in N applications" counts jobs, not applications, on the Dashboard

**File:** `ui/src/lib/queue.ts:56` (used by `ui/src/components/QuestionsBox.tsx`)
**Issue:** With `?all=1`, `times_seen` is the number of job links, including `new`, dismissed and skipped jobs that never became applications. "Asked in 4 applications" can overstate. The tests pin this exact text, so a wording change must update them.
**Fix:** Use neutral wording such as "Asked on N jobs", or leave it.

### IN-03: Fixed sleeps in UI smoke helpers

**File:** `api/test_ui_smoke.py` (`poll_stats`, `poll_gaps`)
**Issue:** `page.wait_for_timeout(150)` after the response waits for React to render. A slow CI machine can make this flaky.
**Fix:** Replace it with an `expect(...)` on the rendered change, such as a tile count or the stale notice, as the callers already do.

---

_Reviewed: 2026-12-17_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
