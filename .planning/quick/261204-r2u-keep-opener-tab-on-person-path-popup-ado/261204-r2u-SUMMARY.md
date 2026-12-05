---
phase: quick-261204-r2u
plan: 01
subsystem: autofill
tags: [autofill, popup-adoption, sso, review-gap-closure]
requires: []
provides:
  - "Slot.parent_page: person-path popups keep their opener open and untracked; _reap returns the job to it when the popup closes before Submit"
affects: [api/autofill.py, api/test_autofill.py]
key-files:
  modified: [api/autofill.py, api/test_autofill.py]
decisions:
  - "Sibling field parent_page (not board_page) so a board-origin chain still falls back to the board after the parent"
metrics:
  completed: 2026-12-04
status: complete
actuals:
  tasks: 2
  commits: 0  # user rule: nothing staged or committed; changes left unstaged for review
---

# Quick 261204-r2u: Keep opener tab on person-path popup adoption

CR-01, WR-01, WR-02 and WR-03 of the 06-06 review are closed: a person-opened popup (SSO sign-in) no longer closes its opener, and when the popup closes the job returns to the opener, which is rescanned and filled.

## Changes

- `api/autofill.py`: `Slot.parent_page`; `_adopt` sets it instead of closing the old page on the person path (only the app's own Apply click still closes the listing, D-06); `_reap` gets one branch (live, untracked parent first, then the board fall-back, then requeue) with the same reset as adoption; ponytail comment and `_adopt` docstring rewritten with the one-level ceiling and upgrade path.
- `api/test_autofill.py`: `/sso_only` and `/form_terms` fixtures, `close_tabs` helper, `test_sso_popup_falls_back_to_opener`, `test_stranger_popup_not_adopted` (opener check plus positive control), `test_form_page_keeps_popups` (has_form guard), and `test_popup_after_board_fallback` hardened (finally cleanup, `wait_for_url` before ticking, data-jh probe replacing the empty-value check, D now asserted open and untracked with `parent_page is d`).

## Verification

- RED: `test_sso_popup_falls_back_to_opener` failed on unchanged autofill.py with `AssertionError: the opener was closed`.
- Task-1 check: `ok: 6 tests in 30.5 s`, `live browser: ok`.
- Full `api/test_autofill.py`: `ok: 74 tests in 114.0 s`, `live browser: ok`. `api/test_api.py`: `ok: 71 tests`.
- Diff gate: no change to `_pick_apply`, `APPLY_RE`, `APPLY_DENY_RE` or the opener check; every new test asserts `COUNTS["POST /post"] == 0`.

## Deviations from Plan

None. Task 2's step 3 (hardening of `test_popup_after_board_fallback`) was applied in the same edit as Task 1's step 9, since both rewrite that test. The `commits: 0` is intentional under the user's no-commit rule, not a missing commit. The human-check (real SSO sign-in on Chrome/Edge) was not run.

## Known Stubs

None.

## Self-Check: PASSED

Files modified exist; nothing staged (`git diff --cached --quiet` succeeds); HEAD is a3122f2.
