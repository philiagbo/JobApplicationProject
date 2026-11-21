---
phase: 05-autofill-worker
plan: 02
subsystem: api
tags: [playwright, autofill, sqlite, forms]

requires:
  - phase: 05-autofill-worker
    provides: autofill thread, scan/mark/sig page script, plan_field for profile fields
provides:
  - fixed-order plan_field covering select, radio, checkbox, file, cover-letter text area and widget kinds
  - required-based ready or needs_input status with a three-field reason and the CV reason
  - db.cover_letter_text (one reader for the route and the autofill) and db.record_unanswered
  - Form A and Form B fixtures and 10 new tests
affects: [05-03, 05-04, 05-05, 06-apply-queue-ui]

requirements-completed: [FILL-02, FILL-03]

actuals:
  tokens: 23000
  tasks: 3
  commits: 3
plan_head_before: ef81d47fcaa954053fd267fe796c9b69bbb457b1
plan_head_after: 8055d7461d91914d40e175631da415c390c4b51a

tech-stack:
  added: []
  patterns:
    - "plan_field: first matching rule wins, result always {action, value, color, unanswered, cv_missing}"
    - "Fields addressed only by integer data-jh / data-jh-opt tags; page text never reaches a selector"
    - "Stored CV file name is tracked per tab (Slot.cv), so a CV uploaded later re-plans an open tab"

key-files:
  created: [api/tests/form_a.html, api/tests/form_b.html]
  modified: [api/autofill.py, api/autofill.js, api/db.py, api/app.py, api/test_autofill.py]

key-decisions:
  - "A required unchecked checkbox is red (not filled); an optional one answered No is skipped and counts as filled"
  - "unanswered holds only required text, text area, select, radio and checkbox questions, once per job (Slot.counted)"
  - "Widgets and file inputs are never recorded in unanswered; they still block ready when required"
  - "The cover letter is built lazily, only when an empty cover-letter text area is scanned"

patterns-established:
  - "Multi-select, date/time/color/range inputs, role combobox/listbox, contenteditable and aria-haspopup inputs are widgets (always red)"
  - "Radio groups are one descriptor; checkboxes sharing a name are one widget"

status: complete
completed: 2026-11-21
---

# Phase 5 Plan 02: Autofill Rules Summary

**plan_field now fills every native field kind by a fixed rule order (profile, exact then fuzzy saved answer with option mapping, stored CV, cover letter only where a box exists), outlines unknowns red and fuzzy fills amber, and decides ready or needs_input from required fields only.**

## Performance

- **Duration:** about 25 min
- **Tasks:** 3
- **Files modified:** 7 (2 new fixtures)

## Accomplishments

- Form A (no cover letter, required visa select, no saved visa answer) ends needs_input "Do you require visa sponsorship?" with name, email, phone and CV filled and the select red. Form B with a saved "No" ends ready with the visa option amber, the cover letter in the cover-letter box and the optional extra box red.
- Radios, checkboxes, widgets, cross-origin iframes, pre-filled fields, hidden and password inputs are handled by the fixed order; password inputs are never tagged or read.
- A CV stored on the Profile page while a tab is open is attached on the next pass, and the CV reason clears.
- `GET /api/jobs/<id>/cover-letter` and the autofill share `db.cover_letter_text`; test_api.py still passes (64).

## Task Commits

1. **Task 1: tracer, Form A needs the visa answer** - `2acb7c9` (feat)
2. **Task 2: Form B ready with fuzzy visa answer and cover letter** - `b79cb2a` (feat)
3. **Task 3: every field kind and rule** - `8055d74` (feat)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] CV-missing reason could be blank**
- **Found during:** Task 1
- **Issue:** The first draft excluded every CV-like field from the "other fields" part of the reason, so a required CV field whose upload failed (CV present) would give needs_input with an empty reason.
- **Fix:** Only fields flagged cv_missing are left out of the label list; the CV reason is added when any required unfilled field is flagged.
- **Files modified:** api/autofill.py
- **Commit:** 2acb7c9

### Other notes

- `_step`'s `Slot.cv` re-plan (listed under Task 3 in the plan) landed in Task 1's commit because the CV upload path needed it; Task 3's `test_cv_missing_and_present` covers it.
- `api/test_autofill.py` in the Task 1 commit reads `api/tests/form_b.html` at import, which is added by the Task 2 commit, so Task 1 alone does not import cleanly. Task 2 and 3 onward are fine.
- Tasks 2 and 3 are `tdd="true"`: tests were written and run first. Red was a missing `db.cover_letter_text` attribute (Task 2) and the radio assertion in `test_plan_field_order` (Task 3). Each task is one commit, not separate test and feat commits, as in 05-01. Four of the Task 3 live tests (no fields, first three, unanswered once, CV missing) passed on first run because Tasks 1 and 2 already covered them.
- Verify output was not redirected to `/tmp/jh-autofill-02.out`; runs were read directly.

## Issues Encountered

None beyond the above. `test_ui_smoke.py` was not run (known flaky, outside this plan).

## Verification

- `test_autofill.py`: `ok: 27 tests`, `live browser: ok` (two consecutive full runs)
- `test_core.py` 81, `test_api.py` 64, `test_watcher.py` 18, `test_gmail.py` 51, `test_details.py` 55: all ok
- Acceptance greps: no `DEFAULT_COVER_LETTER` left in app.py; `cv_file_name()` used twice in autofill.py code; 4 `ponytail:` comments; `data-jh-opt` and `contenteditable` in autofill.js

## Known Stubs

None. Live ATS variety (D-12/D-14) is a documented ceiling, not a stub; the end-of-phase human check covers one real ATS page.

## Threat Flags

None beyond the plan's threat model (T-05-06 to T-05-09 mitigated: integer tags only, password inputs skipped, CV path fixed, unanswered once per job).

## Self-Check: PASSED

- Files: api/tests/form_a.html, api/tests/form_b.html, api/autofill.py, api/autofill.js, api/db.py, api/app.py, api/test_autofill.py found
- Commits: 2acb7c9, b79cb2a, 8055d74 found
