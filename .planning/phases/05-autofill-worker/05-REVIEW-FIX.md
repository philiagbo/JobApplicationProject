---
phase: 05-autofill-worker
fixed_at: 2026-11-21T00:00:00Z
review_path: .planning/phases/05-autofill-worker/05-REVIEW.md
iteration: 1
findings_in_scope: 7
fixed: 6
skipped: 1
status: partial
---

# Phase 5: Code Review Fix Report

**Fixed at:** 2026-11-21
**Source review:** .planning/phases/05-autofill-worker/05-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 7 (1 critical, 6 warning)
- Fixed: 6 (one of them, WR-01, only in part)
- Skipped: 1 (WR-05, a `ponytail:` note was added instead of a code change)

**No commits were made** (user approval is required before every commit). All changes are unstaged in the working tree on branch `phase-4`, in the main checkout with no worktree. Each fix below lists the files it touched, so they can be committed one at a time. `api/autofill.py` and `api/test_autofill.py` carry several fixes each, so a per-fix commit needs `git add -p`.

**Verification:** run in the main checkout from `api/`: `../.venv/bin/python -m pytest test_autofill.py test_core.py -q` gave `2 failed, 132 passed in 77.68s`. The same two failures occur before any change (baseline: `2 failed, 132 passed`): `test_core.py::test_private_host_shorthands_refused` and `test_core.py::test_fetchable_resolves_every_address`. Both assert that `lan.example` is refused as a private host, and that depends on this machine's DNS. They are unrelated to these fixes. The live-browser tests ran (a real Edge or Chrome opened) and passed, including with the sandbox flag. Syntax checks: `ast.parse` on `autofill.py`, `node -c` on `autofill.js`.

## Fixed Issues

### CR-01: Any form submit worded "Send" / "Submit" / "Apply" marks the job applied

**Status:** fixed: requires human verification (word-list logic)
**Files modified:** `api/autofill.py`, `api/test_autofill.py`
**Applied fix:**
- `FINAL_RE` is now a whole-text match (`fullmatch`). It accepts "Submit" and "Submit now". It also accepts submit, send or apply followed by "application" or "form", with an optional my/your/the and an optional "now".
- Bare "Send", "Apply" and "Apply now" are no longer final for a native submit, and neither are "Send code", "Send me a code" and "Apply filters". This is the reviewer's stated minimum.
- `NOT_FINAL_RE` is removed (the whole-text match covers it). A small `_plain()` helper normalises text for both `_is_final` and `_click_final`.
- `_on_call` now ignores `submit` and `click` reports while `slot.pw` is true (a password input was seen on the last pass), so login and create-account walls are never final.
- Test `test_submit_text_rule` is updated: "Send", "Apply", "Send code", "Send me a code", "Apply filters" and "Apply now" must not apply. "Submit", "Send application", "Send the form" and similar must apply. A `slot.pw` case is added.
- Not done: the reviewer's extra suggestions to require `slot.has_form` and to ignore reports from other frames. Both would change the submit contract and the unit-slot fixtures. The password guard and the tighter wording cover the named false positives.
- Trade-off: a real in-form button reading just "Apply" or "Send" is no longer detected. "Mark as applied" in the bar covers it (D-21), and that failure can be recovered from, unlike a false `applied`.

### WR-01: The page-callable binding lets any script read the profile and answers

**Status:** fixed in part
**Files modified:** `api/autofill.js`, `api/autofill.py` (comment only), `api/test_autofill.py`
**Applied fix:**
- `autofill.js` captures `window["__JH__"]` into `nativeCall` at init-script time and deletes the global. `call()` uses `nativeCall`. I confirmed in a scratch Playwright script, and again with the live tests, that the binding still works after the delete. The bar poll in `test_bar_live` depends on it.
- Tests: the two helpers that called `window[BINDING](...)` from the page cannot work any more. They now call `autofill._on_call` directly for `state` and `panel`. `test_bar_live` also asserts `typeof window[BINDING] === "undefined"`.
- Not done: restricting `panel` to frames whose host is still a board host (`core.is_board`), and stopping `state` from leaking the title to cross-origin iframes. With the global removed, page scripts can no longer call either. I left the frame-host check out because it needs frame URL plumbing and new test fixtures.

### WR-02: A submit seen in the same tick as a window close is dropped and the job requeued

**Status:** fixed: requires human verification (ordering logic)
**Files modified:** `api/autofill.py`
**Applied fix:** `tick()` now calls `_flush(conn)` before the first `_lost_context(conn)`. A pending submit is written as `applied` before a closed window can requeue the slot. A persistent flush failure now stops the tick before `_lost_context`, but it is retried on the next tick, as the existing `_flush` comment describes. No dedicated test was added: it needs a threaded close/submit race.

### WR-03: The visible, long-lived browser is launched with Playwright's default `--no-sandbox`

**Files modified:** `api/browser.py`
**Applied fix:** `launch_visible` passes `chromium_sandbox=True` to `launch_persistent_context`. `launch_headless` is unchanged. A launch failure still raises `Error` and goes through the existing `BrowserUnavailable` path. The sandbox has only been exercised on this macOS machine. The Windows target PC with Edge or Chrome has not been tried.

### WR-04: The autofill thread can die silently on a transient DB error

**Files modified:** `api/autofill.py`
**Applied fix:** `_loop` wraps `_drain()` in `try/except Exception`. It logs with `log.exception("Autofill loop error")` and sleeps 5 s, so a locked database in `_busy()` no longer kills the thread.

### WR-06: Profile fill uses substring label matching, so the applicant's details land in other people's fields

**Status:** fixed: requires human verification (matching heuristic)
**Files modified:** `api/autofill.py`, `api/test_autofill.py`
**Applied fix:** `_profile_value` returns `None` when the normalised label contains referee, reference, manager, supervisor, emergency, employer, recruiter or friend. This check runs before the `autocomplete`, `type` and label rules, so a "Referee email" with `type=email` is skipped too. Those fields fall through to saved answers or red. `test_plan_field_order` gains cases for "Referee email", "Manager's phone" and "Emergency contact phone". Trade-off: a legitimate label such as "Employer email", or "Reference" used for the applicant's own details, is now left for the person.

## Skipped Issues

### WR-05: A required CV file input that is hidden is neither filled nor reported

**File:** `api/autofill.js:29-31`
**Reason:** skipped as a code change because it is risky. A file input is what `_has_form` and `_apply_first` use to decide a page is the application form (a page with no file input and at most 2 fields is treated as a listing and Apply is clicked first). Making hidden file inputs eligible would change that for every job-board and listing page that carries a hidden upload widget, and could stop the one Apply click. The reviewer allowed the alternative, so I added a `ponytail:` note above `eligible()` that names the ceiling and the precondition for lifting it.
**Original issue:** `eligible()` requires visible client rects, so a hidden `<input type=file>` behind a styled button is never scanned. The CV is not uploaded, D-17 never fires, and a required CV is not counted as unfilled.

## Out of scope (fix_scope: critical_warning)

IN-01 to IN-04 were not attempted.

---

_Fixed: 2026-11-21_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
