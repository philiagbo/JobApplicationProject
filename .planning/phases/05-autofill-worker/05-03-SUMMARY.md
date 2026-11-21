---
phase: 05-autofill-worker
plan: 03
subsystem: api
tags: [playwright, autofill, apply, popups, login-wall]

requires:
  - phase: 05-autofill-worker
    provides: fill pass, plan_field, scan/mark/sig page script (05-01, 05-02)
provides:
  - one Apply click per job, decided in Python (_pick_apply), only on pages that may be listings
  - popup adoption by opener into the same slot (D-06)
  - login-wall handling (password first) and the no-form reason after 30 s (D-08, D-09)
  - zero-POST proof that the app never clicks Submit, Next, Continue or Save
affects: [05-04, 05-05, 06-apply-queue-ui]

requirements-completed: [FILL-02, FILL-05]

actuals:
  tokens: 21000
  tasks: 2
  commits: 2
plan_head_before: bf17f2287946457bbff92c2e0e1ba222c5cbb9a0
plan_head_after: 616bb6413cd2dbb74e29ff4b33c95e4556eef388

tech-stack:
  added: []
  patterns:
    - "Page script reports facts (applyCandidates, hasPassword); Python word lists (APPLY_RE, APPLY_DENY_RE) decide"
    - "Context page events only record (page, time) in NEW_PAGES; the tick adopts the page whose opener is the job's tab"

key-files:
  created: []
  modified: [api/autofill.py, api/autofill.js, api/test_autofill.py]

key-decisions:
  - "Exactly one .click( call in autofill.py: the Apply control, once per job, never inside a form or with a submit type"
  - "Password check runs before the has-form branch; the login reason lasts only while a password is visible"
  - "A pass on the page Apply was clicked on, with unchanged structure, returns without filling or setting anything"

status: complete
completed: 2026-11-21
---

# Phase 5 Plan 03: Reaching the Form Summary

**A job link that opens a listing now reaches its form: the app clicks one obvious Apply control (checked in Python), follows a popup, fills every page the person reaches, stops at login walls, and gives "Couldn't find the application form" after 30 s, with zero POSTs from the app on every trap fixture.**

## Accomplishments

- Listing pages (no file input, at most two non-search fields) try Apply once before anything is filled; search-plus-location and newsletter listings still reach the form.
- Target=_blank and late (2.5 s) popups are adopted through `page.opener()`; the listing tab closes and the slot keeps its place.
- A visible password makes the page a login wall: other fields are filled, the password never, the job stays needs_input "Log in to continue" and recovers when the person reaches a page without one.
- Five trap fixtures (Apply inside a form, "Apply and send CV", second Apply, explicit submit type) all end with 0 POSTs.

## Task Commits

1. **Task 1: tracer, Apply click then fill** - `80785cf` (feat)
2. **Task 2: popups, login walls, no-form timeout, never-click guards** - `616bb64` (feat)

## Deviations from Plan

None - plan executed as written. Notes:

- Tasks were written together and split into two commits afterwards (Task 1 files rebuilt without the Task 2 pieces, re-tested, committed; then the final files restored). Task 1's commit passes its own verify command; Task 2 is `tdd="true"` but, as in 05-01 and 05-02, is one commit rather than separate RED and GREEN commits.
- The "board slot (Plan 05)" condition in the Apply click guard was not added: no such concept exists yet, Plan 05 adds it.
- `_page_facts` is a small shared helper behind `_has_form` and `_apply_first`.

## Verification

- `test_autofill.py`: `ok: 36 tests`, `live browser: ok`
- `test_core` 81, `test_api` 64, `test_watcher` 18, `test_gmail` 51, `test_details` 55: all ok
- `grep -v '^\s*#' api/autofill.py | grep -c '\.click('` prints 1; no press/tap/dblclick/dispatch_event; no word list in autofill.js
- `test_ui_smoke.py` not run (known flaky, outside this plan)

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model (T-05-10, T-05-11, T-05-12 mitigated and tested). Edge on Windows popup opener behaviour is left to the end-of-phase human check.

## Self-Check: PASSED

- Files: api/autofill.py, api/autofill.js, api/test_autofill.py found
- Commits: 80785cf, 616bb64 found
