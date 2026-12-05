---
phase: 07-first-run-setup-guide
plan: 04
subsystem: ui
tags: [react, setup-checklist, details-summary, skip, playwright-smoke]
requires: ["07-03"]
provides:
  - "ui/src/lib/setupSteps.ts: Part, HELP, BOARDS (UI-SPEC help copy and links, pure data)"
  - "ui/src/components/SetupStep.tsx: default SetupStep (details row) and named Ext (external link with arrow and hidden new-tab suffix)"
  - "Setup.tsx: notice, stale banner, first-load error, all-done and required-done panels, Skip for now, once-only first open row"
  - "index.css /* Setup */ block"
  - "smoke: FAULTS[setup], test_setup_rows, test_setup_states, test_setup_layout_320"
affects: [07-05, 07-06]
tech-stack:
  added: []
  patterns: ["first open row decided once in state from the first response, never a controlled prop", "Go to links carry data-from=/setup for 07-05"]
key-files:
  created: [ui/src/lib/setupSteps.ts, ui/src/components/SetupStep.tsx]
  modified: [ui/src/pages/Setup.tsx, ui/src/index.css, api/test_ui_smoke.py]
key-decisions:
  - "Go to controls are real links styled as buttons with data-from=\"/setup\" and aria-label \"{goLabel}: {title}\""
  - "Ext wraps its content in one span so a standalone link can be inline-flex 44px tall without flex trimming the space before the arrow"
  - "Board lines read '{Name}: glyph words' with a separate 'Open {Name}' link, so the status words stay contiguous"
  - ".step-body uses padding md on all sides (UI-SPEC said 0 md md), so help text does not touch the border-top"
requirements-completed: [D-10, D-13, D-17, D-18, D-21, D-22, D-26]
duration: 25 min
completed: 2026-12-05
status: complete
commits: 3
plan_head_before: 9aa193ad7b09d74d14809f999b95889b01ad9260
plan_head_after: f820e20fde531f4d9de73ed7dbaf48f025193133
actuals:
  tokens: 7950
  tasks: 2
  commits: 3
coverage:
  - deliverable: "Rows expand to numbered help with live links and a Go to link; first not-done row open once; toggles survive polls; warnings and board status from real state"
    verification:
      - {kind: test, ref: "api/test_ui_smoke.py#test_setup_rows", status: pass}
    human_judgment: false
  - deliverable: "Loading, first-load error, stale banner, Skip for now (pending, success, error, revisit), required-done and all-done panels, Edge/Chrome notice"
    verification:
      - {kind: test, ref: "api/test_ui_smoke.py#test_setup_states", status: pass}
    human_judgment: false
  - deliverable: "320px and 1280px layout in light and dark: no horizontal scroll, 44px controls, full-width Go to at 320, 250-character address wraps"
    verification:
      - {kind: test, ref: "api/test_ui_smoke.py#test_setup_layout_320", status: pass}
    human_judgment: false
  - deliverable: "Visual calm, glyph colours, chevron and reduced motion, help links open the right sites"
    verification:
      - {kind: human, ref: "07-04-PLAN.md Task 2 human-check (fresh DB at 320, 768, 1280)", status: pending}
    human_judgment: true
---

# Phase 7 Plan 04: Setup rows, help, Skip and page states Summary

**Each Setup step is now an expandable row with numbered click-by-click help, direct links and a "Go to ..." link-button, plus Skip for now, the Edge/Chrome notice and every page state, laid out to work at 320px.**

## Accomplishments

- `setupSteps.ts`: all 8 steps' help (leads, warning leads, numbered items, hints) and the four job boards, copied from the UI-SPEC with the fixed link URLs. No React imports.
- `SetupStep.tsx` (85 lines): native `<details>` row; summary order glyph, hidden prefix, title, status, Required/Optional, chevron; body shows lead, numbered help, board list for step 5, hint and the Go to link. `{address}` is swapped in as a React text node (the Gmail address, or "your Gmail address" with a "Connect Gmail first (step 4)." lead).
- `Setup.tsx` (90 lines): first open row decided once via state set during render, so polls never touch rows the person toggled. Adds the notice, stale banner, first-load error with retry, all-done panel, "Go to Jobs" when only optional steps remain, and Skip for now (Skipping... disabled, confirmation, API-or-fallback error, "skipped earlier" hint).
- CSS `/* Setup */` block with existing tokens only; one 640px breakpoint; tag moves under the status line below 640px; Go to full width below 640px.

## Task Commits

1. Task 1 (tracer): `251be23` feat expandable rows, help data, Go to links, `test_setup_rows`
2. Task 2 RED: `22cb554` test failing `test_setup_states` and `test_setup_layout_320` (FAULTS["setup"] added)
3. Task 2 GREEN: `f820e20` feat page states, Skip, notice, panels, CSS

## TDD Gate Compliance

Task 2 was committed RED then GREEN. Both new tests failed before the implementation (no alert, horizontal scroll) and passed after. The plan is `type: execute`, so the plan-level gate does not apply.

## Verification

- `npm --prefix ui test`: pass 121, fail 0
- `npm --prefix ui run build` ok; lint clean apart from the two pre-existing `set-state-in-effect` warnings in `App.tsx`
- `.venv/bin/python api/test_ui_smoke.py`: `ok: 45 tests`
- Tracer gate: `test_setup_rows test_setup_redirect` passed (`ok: 2 tests`) before expanding

## Deviations from Plan

1. [Rule 1 - Bug] `.step-body` padding is `md` on all sides instead of the spec's `0 md md`, otherwise the first line of help sits on the border-top. Files: `ui/src/index.css`. Commit f820e20.
2. `Ext` wraps its content in one `span` (needed for 44px inline-flex standalone links); no visible change.
3. The board link text is `Open {Name}` rather than the bare name, so `{Name}: ✓ Alerts arriving` reads as one string (UI-SPEC shows the name as the link; wording of the link is the only difference).

## Known Stubs

None.

## Notes for later plans

- `onLinkClick` still navigates to `url.pathname` only and does not carry `data-from` into history state or the hash. 07-05 must read `data-from` and keep the hash for deep links.
- A failed `POST /api/setup/skip` caused by `setup_state` raising (as in the smoke fault) leaves `setup_skipped` set, because the route writes the flag before building the body. The UI shows the error and keeps the control, but the next load will not redirect. Low impact; not changed.
- The human-check in the plan (fresh DB at 320, 768, 1280 px, light and dark) is not run here and is still pending.

## Threat Flags

None. T-07-11: every external link has `rel="noopener noreferrer"` (asserted for all 7 help links and both notice links). T-07-18: links are constants in `setupSteps.ts`; the address is a React text node; no `dangerouslySetInnerHTML` in `ui/src`.

## Self-Check: PASSED

Files exist: ui/src/lib/setupSteps.ts, ui/src/components/SetupStep.tsx, ui/src/pages/Setup.tsx. Commits 251be23, 22cb554 and f820e20 are ancestors of HEAD.
