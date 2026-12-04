---
phase: 06-apply-queue-api
plan: 06
subsystem: autofill
tags: [playwright, popup-adoption, gap-closure, G-06-4]
requires: ["06-03", "06-05"]
provides:
  - "_adopt tracks a new tab the job's page opens, whoever clicked, while that page has no form and no password"
  - "clicked_apply reset when the board hands over a fresh employer tab"
affects: [api/autofill.py, api/test_autofill.py]
tech-stack:
  added: []
  patterns: ["scan gate: slot.sig is None keeps the job on an unscanned page"]
key-files:
  created: []
  modified:
    - api/autofill.py
    - api/test_autofill.py
    - .planning/debug/successfactors-autofill-missing.md
key-decisions:
  - "Person-opened popups are adopted only from a scanned page with no form and no password, and only if public non-board http (T-06-19)"
  - "Accepted ceiling (T-06-21): any such popup moves the job and closes the old page; upgrade path is falling back to the opener in _reap"
requirements: [QUEUE-03, FILL-02]
duration: ~25min
completed: 2026-11-30
status: complete
commits: 0
plan_head_before: fa2f596
plan_head_after: fa2f596
actuals:
  tokens: 4000
  tasks: 2
  commits: 0
---

# Phase 6 Plan 06: Popup adoption gap closure (G-06-4) Summary

Autofill now follows the tab the person registers in on SuccessFactors-style portals: a new tab opened from a page with no form and no password becomes the job's tab whoever clicked, and a fresh employer tab handed over by the board gets its own Apply click.

## What changed

- `api/autofill.py` `_adopt` only (plus comments): non-board early return is now `slot.has_form or slot.pw`; `app_click` keeps the app's own Apply popup path unguarded; a scan gate (`slot.sig is None`) keeps an unscanned page from losing the job; the URL guard (blank, non-http, board hosts) now applies to every non-app_click adoption; the board branch resets `slot.clicked_apply = False`. Docstring, ponytail ceiling comment, `Slot.clicked_apply` and `NEW_PAGES` comments updated.
- `api/test_autofill.py`: fixtures `/board_emp`, `/emp_listing`, `/sf_job`, `/signin_sso` and live test `test_popup_after_board_fallback`.
- Debug session `successfactors-autofill-missing.md`: Resolution fix, verification, files_changed filled in (frontmatter status untouched).

## Verification

- RED on unchanged autofill.py: `AssertionError: timed out waiting for: <lambda>` at the wait after the person reopens the employer popup (`ticks(lambda: autofill.slots[j].page is not board_page and url_path(j) == "/sf_job")`).
- GREEN: 5-test verify printed `ok: 5 tests in 29.1 s` / `live browser: ok`.
- Full `api/test_autofill.py`: `ok: 71 tests in 109.8 s` / `live browser: ok`. `api/test_api.py`: `ok: 71 tests`.
- Plan verification loop over test_core, test_api, test_watcher, test_gmail, test_details, test_autofill printed `all-green`.
- Done greps: `slot.clicked_apply = False` 1, `slot.has_form or slot.pw` 1, `slot.sig is None` 1, `slot.apply_at is None` 0, `def test_popup_after_board_fallback` 1.
- App never clicks Submit: `COUNTS["POST /post"] == 0` asserted in the new test.

## Deviations from Plan

None - plan executed as written. Per the dispatch override, nothing was staged or committed (so `commits: 0`, HEAD still fa2f596), and STATE.md / ROADMAP.md were not updated; the orchestrator does both.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model (T-06-19, T-06-20, T-06-21).

## Human check pending

Task 2's human-check (retest UAT test 4 on a real SuccessFactors flow on Chrome/Edge) has not been run.

## Self-Check: PASSED

Files modified exist; `git diff --cached --quiet` succeeds; HEAD unchanged at fa2f596.
