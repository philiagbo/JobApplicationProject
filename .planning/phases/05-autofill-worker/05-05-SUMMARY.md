---
phase: 05-autofill-worker
plan: 05
subsystem: api
tags: [playwright, autofill, job-boards, copy-panel, demo]

requires:
  - phase: 05-autofill-worker
    provides: binding, bar, slots, tick loop (05-01 to 05-04)
provides:
  - core.is_board (five board domains and sources) and a job-board slot that is opened but never scanned, clicked or filled
  - panel binding op answering only the top frame of a tracked board tab
  - bar "Show answers" copy-paste panel (details, saved answers, cover letter)
  - test_autofill.py --demo harness for the end-of-phase human check
affects: [06-apply-queue-ui]

requirements-completed: [FILL-06]

actuals:
  tokens: 9000
  tasks: 2
  commits: 2
plan_head_before: 0aa46b00c1bebf239b8fe50ab65a43e4bc734ace
plan_head_after: 746774afe0d13c7bf1eef8f04f4af8a3e205407a

tech-stack:
  added: []
  patterns:
    - "Board slots skip _step entirely; the panel op is gated on slot.board and the top frame (parent_frame is a local property)"

key-files:
  created: []
  modified: [api/core.py, api/autofill.py, api/autofill.js, api/test_autofill.py, api/test_core.py]

key-decisions:
  - "A board job holds a cap slot with needs_input and the reason 'Job board: copy answers from the panel' until submit, Mark as applied or a closed tab (D-19)"
  - "A navigation error on a board page is ignored; the board reason wins over 'Page did not load'"
  - "Panel answers use the stored (normalised) question text"

coverage:
  - id: D1
    description: "LinkedIn, Indeed, Reed, CV-Library and Totaljobs jobs open in a tab and are never filled; the bar's panel offers details, saved answers and cover letter to copy"
    requirement: "FILL-06"
    verification:
      - kind: automated_ui
        ref: "api/test_autofill.py#test_tracer_board_panel"
        status: pass
      - kind: automated_ui
        ref: "api/test_autofill.py#test_board_never_operated"
        status: pass
      - kind: unit
        ref: "api/test_core.py#test_is_board"
        status: pass
    human_judgment: false
  - id: D2
    description: "Panel data reaches only the top frame of a tracked board tab"
    verification:
      - kind: unit
        ref: "api/test_autofill.py#test_panel_gate"
        status: pass
    human_judgment: false
  - id: D3
    description: "Copy buttons, bar layout and the whole fixture scenario in a visible window"
    verification: []
    human_judgment: true
    rationale: "The bar lives in a closed shadow root and the clipboard needs a real click; only a person sees it (end-of-phase human check)"

duration: 25min
completed: 2026-11-21
status: complete
---

# Phase 5 Plan 05: Job Boards and Demo Summary

**Job-board jobs (LinkedIn, Indeed, Reed, CV-Library, Totaljobs) open in their own tab and are never scanned, clicked or filled; the bar's "Show answers" panel offers the person's details, saved answers and cover letter with Copy buttons, and `test_autofill.py --demo` runs the whole phase in a visible window.**

## Accomplishments

- `core.is_board(url, source)`: exact host or dot-suffix match on five domains plus five source names; lookalikes (linkedin.com.evil.io, notreed.co.uk) and bad URLs are not boards; `never_fetch` unchanged.
- Board slots: `_open_slot` sets `slot.board`, navigates, and sets needs_input with `REASON_BOARD`; `_step` returns at once for them. They hold a cap slot and requeue on tab close like any slot.
- `panel` op: answers `{profile, answers, cover}` only for a board slot's top frame; non-board, iframe, untracked and done slots get None.
- Bar: "Show answers" toggle (board tabs only) loads the panel once and renders rows through `textContent` inside the closed shadow root, each with a Copy button ("Copied" / "Copy failed"), plus the cover letter.
- `--demo [url ...]`: temp DB, profile, CV, cap 2, five fixture jobs plus any given links, served on 8765, prints the human-check steps and the fixture POST count on Ctrl+C.

## Task Commits

1. **Task 1: board slot, panel op and bar panel (tracer)** - `c12f377` (feat)
2. **Task 2: board rules, panel gate, demo harness tests** - `746774a` (test)

## Verification

- `test_core` 82, `test_api` 64, `test_watcher` 18, `test_gmail` 51, `test_details` 55, `test_autofill` 52 with `live browser: ok`: all ok (`all-green`).
- `autofill.js` has no `.click()`, `.submit()`, `innerHTML` or `dispatchEvent`; `grep -c '\.click('` in autofill.py (non-comment) is 1.
- Demo startup not run on a display: the user's app holds port 8765, and the busy-port message was confirmed instead.
- `test_ui_smoke.py` not run (known flaky, outside this plan).

## Deviations from Plan

None - plan executed as written. Notes: Task 2 is `tdd="true"` but is one commit, as in 05-01 to 05-04. The plan says to fix `api/autofill.py` only if a gate is wrong; none was.

## Issues Encountered

None.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model (T-05-18 to T-05-21 mitigated or accepted as planned).

## Human Check Pending

The end-of-phase human check (Task 2 `<human-check>`, 13 steps) is batched for the person. Run `.venv/bin/python api/test_autofill.py --demo` after stopping the app on port 8765. Step 13 (Windows PC) cannot be done on this Mac and stays pending.

## Next Phase Readiness

Phase 5 plans are complete; ready for the human check and verification.

## Self-Check: PASSED

- Files: api/core.py, api/autofill.py, api/autofill.js, api/test_autofill.py, api/test_core.py found
- Commits: c12f377, 746774a found
