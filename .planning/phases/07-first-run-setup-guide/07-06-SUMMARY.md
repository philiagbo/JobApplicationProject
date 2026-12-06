---
phase: 07-first-run-setup-guide
plan: 06
subsystem: ui
tags: [react, profile, cover-letter, settings, playwright-smoke, phase-gate]
requires: ["07-01", "07-02", "07-05"]
provides:
  - "ui/src/components/CoverLetter.tsx: Profile Cover letter section (h2#cover-letter, tabIndex -1) with its own save through PUT /api/settings {cover_letter_template}"
  - "Profile type gains cover_letter and cover_letter_default; Details omits both so PUT /api/profile never sends them"
  - "smoke: cover letter states and 320px layout tests"
affects: [07-07]
tech-stack:
  added: []
  patterns: ["a section with its own save is independent of Save details; baseline becomes the response's cover_letter_template"]
key-files:
  created: [ui/src/components/CoverLetter.tsx]
  modified: [ui/src/api.ts, ui/src/lib/profileForm.ts, ui/src/lib/profileForm.test.ts, ui/src/pages/Profile.tsx, ui/src/index.css, api/test_ui_smoke.py]
key-decisions:
  - "Save is enabled when the text differs from the saved letter; an empty saved letter counts as differing, so the unchanged standard letter can be saved on a fresh install (D-30)"
  - "Task 3 (Windows zip human check) was not run: superseded by 07-07 Task 4 after distribution changed to clone-and-run (D-32..D-37)"
requirements-completed: [UI-04, D-24, D-25, D-30]
duration: n/a
completed: 2026-12-06
status: complete
commits: 3
plan_head_before: db24de5f115620308dcdadff126217c7ee3d7668
plan_head_after: 0bc5fed595beade6188f29d8bb10cc243b1c899f
actuals:
  tokens: 9000
  tasks: 2
  commits: 3
coverage:
  - deliverable: "Profile Cover letter section saves through PUT /api/settings, independent of Save details, and marks Setup step 7 done"
    verification:
      - {kind: test, ref: "api/test_ui_smoke.py#test_cover_letter", status: pass}
    human_judgment: false
  - deliverable: "A 5,000-character letter scrolls inside the textarea at 320px with no horizontal scroll"
    verification:
      - {kind: test, ref: "api/test_ui_smoke.py (cover letter layout test)", status: pass}
    human_judgment: false
  - deliverable: "Windows zip human check"
    verification:
      - {kind: human, ref: "07-07-PLAN.md Task 4 (supersedes 07-06 Task 3)", status: pending}
    human_judgment: true
---

# Phase 7 Plan 06: Profile Cover letter section Summary

**Profile now has a Cover letter section after Your details, with the placeholder hint, a textarea pre-filled with the saved or standard letter, and a Save cover letter button that saves through PUT /api/settings on its own and so completes Setup step 7.**

## Accomplishments

- `CoverLetter.tsx` (new): h2 `#cover-letter` (tabIndex -1) so Setup step 7's Go to Profile lands on `/profile#cover-letter`; hint listing the placeholders; labelled textarea "Your cover letter"; Strong "Save cover letter" button enabled only when the text differs from the saved letter; "Saving…" while saving; failed save shows the API string or the fallback message and keeps the typed text; an emptied box shows "Leave it empty to use the standard letter.".
- `api.ts` / `profileForm.ts`: `Profile` carries `cover_letter` and `cover_letter_default`; `Details` omits them so PUT /api/profile never sends them.
- `Profile.tsx` renders the section after Your details, only once Profile has loaded.
- `index.css`: textarea keeps a 240px minimum height, scrolls vertically only, no horizontal scroll at 320px.
- Smoke tests for the section's states and its 320px layout (suite now 50 tests).

## Task Commits

1. Task 1 (tracer): `d46c642` feat Profile Cover letter section with its own save
2. Task 2 RED: `aeca19b` test failing cover letter states and layout smoke test
3. Task 2 GREEN: `0bc5fed` feat cover letter textarea and button layout

Task 3 (Windows zip human check) was not run: SUPERSEDED by 07-07 Task 4 after the user changed distribution to clone-and-run (D-32..D-37). No zip is built or checked; `package.py` is removed in 07-07.

## TDD Gate Compliance

Task 2 was committed RED (`aeca19b`, failing states and layout test) then GREEN (`0bc5fed`). The plan is `type: execute`, so the plan-level gate does not apply.

## Deviations from Plan

### Superseded

**Task 3 not executed** (Windows zip human check, and the `package.py` zip build it relied on). Replaced by 07-07 Task 4, a fresh-clone check on a Windows PC and a Mac. Not a failure; the distribution decision changed (D-32..D-37).

Otherwise none recorded.

## Verification (full phase gate at 0bc5fed)

- Python: `test_api.py` 71, `test_core.py` 82, `test_watcher.py` 20, `test_gmail.py` 51, `test_details.py` 55, `test_setup.py` 13, `test_autofill.py` ok 74 with the live browser ok
- `npm --prefix ui test`: 121 pass
- `npm --prefix ui run lint`: 0 errors (2 pre-existing warnings, `App.tsx:38` and `App.tsx:72`)
- `npm --prefix ui run build`: clean
- `.venv/bin/python api/test_ui_smoke.py`: `ok: 50 tests`
- zip check (`test_package_zip`): ok 24 (that test is removed by 07-07)

## Follow-ups

- `test_autofill.py` prints `RuntimeError: tab failed` during a passing run. It passes anyway, but the line should be looked at in code review.

## Known Stubs

None.

## Threat Flags

None. The cover letter text goes through the existing PUT /api/settings; no new endpoint or trust boundary.

## Self-Check: PASSED

- ui/src/components/CoverLetter.tsx: FOUND
- Commits d46c642, aeca19b, 0bc5fed: FOUND
