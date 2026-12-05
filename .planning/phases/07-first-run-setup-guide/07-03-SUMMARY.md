---
phase: 07-first-run-setup-guide
plan: 03
subsystem: ui
tags: [react, setup-checklist, redirect, nav-badge, node-test, playwright-smoke]
requires: ["07-01"]
provides:
  - "ui/src/lib/setup.ts: STEP_TITLES, BOARD_NAMES, needsSetup, badgeCount, rowView, firstOpenId, progressLine, introText, allDone"
  - "ui/src/pages/Setup.tsx: h1, intro, progress line, ol.steps with glyph, title and real-state status"
  - "App-level /api/setup poll (5 s on /setup, 30 s elsewhere), one-shot replaceState redirect from /, Loading Job Helper gate, Setup nav item with badge"
  - "router navigate(to, replace = false); api.ts StepId, SetupStepState, SetupState"
  - "smoke helpers fresh() (sets setup_skipped), unskip(), setup_required_done(); test_setup_redirect"
affects: [07-04, 07-05, 07-06]
tech-stack:
  added: []
  patterns: ["all setup wording in pure tested functions in lib/setup.ts", "redirect decided once per page load via a decided flag"]
key-files:
  created: [ui/src/lib/setup.ts, ui/src/lib/setup.test.ts, ui/src/pages/Setup.tsx]
  modified: [ui/src/App.tsx, ui/src/api.ts, ui/src/router.ts, api/test_ui_smoke.py]
key-decisions:
  - "Redirect only at / and only on the first answer or error of the page load; a poll error renders Jobs without redirecting"
  - "Setup is the last nav item; poll 5 s while /setup is shown, 30 s elsewhere, refreshed on every path change"
  - "Profile and Settings onSaved refresh both the jobs poll and the setup poll"
  - "allDone is true only when every step is done and none warns"
requirements-completed: [D-08, D-09, D-10, D-12, D-14, D-15, D-16, D-18, D-19, D-20, D-21, D-27, D-29]
duration: 15 min
completed: 2026-12-05
status: complete
commits: 2
plan_head_before: 5442ff1aef0d76abdb59a49c8d72645f95f10142
plan_head_after: fe4b434e79f3a654bba45272b8b3c0acc7cfdcf1
actuals:
  tokens: 6100
  tasks: 2
  commits: 2
coverage:
  - deliverable: "Fresh install opening / shows the loading line, lands once on /setup (replaceState), lists the 8 steps with titles and statuses; Setup nav badge counts what is left; skip set or required steps done means / shows Jobs"
    verification:
      - {kind: test, ref: "api/test_ui_smoke.py#test_setup_redirect", status: pass}
    human_judgment: false
  - deliverable: "Every status, glyph, prefix, target, badge count, first-open id, progress line and intro string"
    verification:
      - {kind: test, ref: "ui/src/lib/setup.test.ts (node --test, 17 new tests)", status: pass}
    human_judgment: false
  - deliverable: "Existing 41 smoke tests unaffected by the gate and redirect"
    verification:
      - {kind: command, ref: ".venv/bin/python api/test_ui_smoke.py -> ok: 42 tests", status: pass}
    human_judgment: false
---

# Phase 7 Plan 03: Setup page, nav badge and one-shot redirect Summary

**A fresh install opening `/` shows a short loading line, lands once on `/setup`, and sees all 8 steps with real-state statuses, intro and progress line; the permanent Setup nav item counts what is left.**

## Accomplishments

- `lib/setup.ts`: pure functions for every visible string (titles, statuses per UI-SPEC, glyph and hidden prefix, Go to targets, badge count, first-open id, progress line, intro, all-done). Board line follows a fixed order, never the API's sorted key order.
- `Setup.tsx` (32 lines): h1, loading status with `aria-busy`, intro, `role="status"` progress line, `ol.steps` with aria-hidden glyph and number, hidden prefix, title and status. React text nodes only.
- `App.tsx`: app-level `usePoll<SetupState>('/api/setup', ...)`, refresh on path change and on Profile/Settings save, `decided` flag giving a once-per-load `navigate('/setup', true)`, `Loading Job Helper…` gate at `/`, Setup badge with accessible name `Setup, {n} steps to finish`.
- `router.ts`: `navigate(to, replace = false)`.
- Smoke: `fresh()` writes `setup_skipped`, helpers `unskip()` and `setup_required_done()`, `test_setup_redirect` covering redirect, focus, title, statuses, badge, no second redirect after Jobs click, redirect on a new load, and no redirect once steps 1-4 are done.

## Task Commits

1. Task 1 (tracer): `854218a` feat Setup page, nav badge and one-shot redirect
2. Task 2: `fe4b434` feat setup logic tests, first-open rule, intro and progress line

## TDD Gate Compliance

Task 2 (`tdd="true"`) was run test-first: `setup.test.ts` was written and failed with `SyntaxError: The requested module './setup.ts' does not provide an export named 'allDone'` before the functions existed. The RED run was not committed separately; tests and implementation landed in one commit (`fe4b434`). The plan is `type: execute`, so the plan-level gate does not apply.

## Verification

`npm --prefix ui test`: pass 121, fail 0. `npm --prefix ui run build` ok. `.venv/bin/python api/test_ui_smoke.py`: `ok: 42 tests`. Lint exits clean with 2 `set-state-in-effect` warnings (App.tsx:38 existed before; :72 is the plan-specified redirect effect).

## Deviations from Plan

None - plan executed as written, apart from the process note above (RED not committed separately).

## Known Stubs

None. The row `li` has no Go to button, help or expansion yet; 07-04 adds them as planned.

## Threat Flags

None. T-07-10: no `dangerouslySetInnerHTML` in `ui/src`. T-07-12: redirect is once per load, skipped on first-poll error and while skipped (covered by `test_setup_redirect`).

## Next Phase Readiness

07-04 can build on `rowView(...).to`, `firstOpenId`, `allDone` and the `setup` prop (`data`, `error`, `refresh`) of `Setup`. Skip control, browser notice, error states, CSS (`.steps`, `.setup-intro`, `.step-status` are unstyled) and the 320px layout are still to do.

## Self-Check: PASSED

Files exist: ui/src/lib/setup.ts, ui/src/lib/setup.test.ts, ui/src/pages/Setup.tsx. Commits 854218a and fe4b434 are ancestors of HEAD.
