---
phase: 08-dashboard
fixed_at: 2026-12-17T00:00:00Z
review_path: .planning/phases/08-dashboard/08-REVIEW.md
iteration: 1
findings_in_scope: 2
fixed: 2
skipped: 0
status: all_fixed
---

# Phase 8: Code Review Fix Report

**Fixed at:** 2026-12-17
**Source review:** .planning/phases/08-dashboard/08-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 2 (Warnings; Info findings left alone by request)
- Fixed: 2
- Skipped: 0

Nothing is committed or staged (user override). Fixes ran in the main checkout, not a worktree, so the diff stays visible to the orchestrator.

## Fixed Issues

### WR-01: A profile gap can be unclearable, and answering it can flip other jobs' links back to unanswered

**Files modified:** `api/db.py`, `api/test_api.py`
**Proposed commit:** `fix(08): WR-01 count finished jobs' question links as answered once any saved answer matches`
**Applied fix:** `list_unanswered` (`api/db.py:530-545`) now selects `j.status` and matches a link from a job outside `QUEUE_STATUSES` with `options=None`, so any non-empty saved answer for the question clears it. Queue-status links keep the exact per-job options match. The memo key gained the queued flag. The `ponytail:` note became a plain comment, since the shortcut it described is gone, and the docstring says the new rule. Test: `test_questions_all_finished_links` (`api/test_api.py:1236`) covers two finished jobs with incompatible option sets (cleared by one answer) and a queued plus finished pair (the queued link still shows with its own options).
**Status note:** a logic change, so it needs a human check that "any saved answer" is right for finished jobs.

### WR-02: The one-time backfill guard is "log is empty", which can re-fire

**Files modified:** `api/db.py`, `api/test_api.py`
**Proposed commit:** `fix(08): WR-02 run the status event backfill once ever, guarded by a settings marker`
**Applied fix:** `init_db` (`api/db.py:120-127`) runs the backfill only while the raw settings row `status_events_backfilled` is absent, then writes it in the same transaction, using the existing `get_raw` helper. The `NOT EXISTS (SELECT 1 FROM status_events)` guard stays, so a database that already has events is only marked, never filled again. The raw row is not in `DEFAULTS`, so `get_settings` and `/api/settings` never expose it. Tests: new `test_status_events_backfill_once` (`api/test_api.py:392`); `test_status_events_backfill` now deletes the marker to model an old database.
**Status note:** a logic change, so it needs a human check. One edge remains: an old database with no marker and an already-empty log (undo emptied it before this fix) is backfilled once more on its first start after the fix.

## Verification

Run in the main checkout (not a worktree), so the numbers reproduce from the tree you are looking at.

- RED: `test_status_events_backfill_once` failed at `api/test_api.py:397` (`assert events(j) == []`, bare `AssertionError`). `test_questions_all_finished_links` failed at the `assert c.get("/api/questions?all=1").get_json() == []` line after the answer was saved (bare `AssertionError`).
- GREEN: both pass, and `test_status_events_backfill` still passes.
- `.venv/bin/python api/test_api.py`: ok: 78 tests.
- `.venv/bin/python api/test_setup.py`: ok: 15 tests.
- `.venv/bin/python api/test_ui_smoke.py`: ok: 56 tests on one run. It is flaky: other runs failed on timeouts in unrelated assertions, including a run on unmodified code via `git stash`.

---

_Fixed: 2026-12-17_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
