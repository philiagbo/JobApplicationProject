---
phase: 07-first-run-setup-guide
plan: 05
subsystem: ui
tags: [react, deep-links, router, focus, back-link, playwright-smoke]
requires: ["07-04"]
provides:
  - "router.ts: navigate(to, replace, from?) keeps the hash and stores history.state {from}; onLinkClick passes pathname + hash and a.dataset.from; useHashTarget(ready)"
  - "ui/src/components/BackToSetup.tsx: default BackToSetup (no props), shown only when history.state.from is /setup"
  - "Target ids (h2, tabIndex -1): your-cv, your-details (Profile), gmail, google-signin, questions"
  - "index.css: .back-link, h2[tabindex=-1] focus outline and scroll margin"
  - "smoke: test_setup_deeplink, test_back_to_setup, test_deeplink_targets"
affects: [07-06]
tech-stack:
  added: []
  patterns: ["useHashTarget(ready) after the page's own fetch; a field scrolls by its section h2 and is focused with preventScroll", "came-from marker lives in history.state, set only by links carrying data-from"]
key-files:
  created: [ui/src/components/BackToSetup.tsx]
  modified: [ui/src/router.ts, ui/src/App.tsx, ui/src/pages/Settings.tsx, ui/src/pages/Profile.tsx, ui/src/pages/Queue.tsx, ui/src/components/GmailConnect.tsx, ui/src/components/GoogleSignin.tsx, ui/src/components/QuestionsBox.tsx, ui/src/index.css, api/test_ui_smoke.py]
key-decisions:
  - "useHashTarget scrolls a field's enclosing section h2 into view, then focuses the field with preventScroll, so the section title stays visible above any field (plan said scrollIntoView on the target)"
  - "Scroll margin is on h2[tabindex=-1] only, not on inputs: scrolling by the heading makes an input margin unnecessary"
  - "Smoke tests load each hash URL via about:blank because Chrome treats a hash-only goto as a same-document jump it handles itself"
requirements-completed: [D-11, D-26, D-29]
duration: 20 min
completed: 2026-12-05
status: complete
commits: 5
plan_head_before: 071b219ce23417e4779f978735256f8b034e691e
plan_head_after: 2da12a1dc841b4112900bcedbf5e4eecdb95ad78
actuals:
  tokens: 9000
  tasks: 3
  commits: 5
coverage:
  - deliverable: "Go to on a Setup row lands on /settings#gmail (and other hashes), scrolls and focuses the target after the page data has loaded; a missing target does nothing"
    verification:
      - {kind: test, ref: "api/test_ui_smoke.py#test_setup_deeplink", status: pass}
      - {kind: test, ref: "api/test_ui_smoke.py#test_deeplink_targets", status: pass}
    human_judgment: false
  - deliverable: "Back to Setup shows on Settings and Profile only after a Setup Go to link, survives refresh, and is absent after a nav-bar click"
    verification:
      - {kind: test, ref: "api/test_ui_smoke.py#test_back_to_setup", status: pass}
    human_judgment: false
  - deliverable: "Focused heading outline is visible for a mouse arrival and the title is not cut off at 320px and 1280px, light and dark"
    verification:
      - {kind: human, ref: "07-05-PLAN.md Task 2 human-check", status: pending}
    human_judgment: true
---

# Phase 7 Plan 05: Deep links and Back to Setup Summary

**Setup's Go to links now keep the URL hash, land on the exact section or field once its data has loaded, and show a Back to Setup link on Settings and Profile only when the person came from Setup.**

## Accomplishments

- `router.ts`: `navigate` compares `pathname + hash` and stores `history.state = {from}` only when a `from` is passed; `onLinkClick` forwards the link's `data-from`, so only Setup's Go to links mark the arrival (a nav-bar click does not). New `useHashTarget(ready)` scrolls and focuses the hash target, ignoring a hash that matches nothing. `useRoute` is still pathname-only.
- `App.tsx` skips the main h1 focus on route change when the URL has a hash.
- `BackToSetup` (new, no props) renders above the Settings and Profile h1.
- Stable ids with `tabIndex={-1}`: `gmail`, `google-signin`, `your-cv`, `your-details`, `questions`; `useHashTarget` wired in Settings, Profile and Queue (Queue waits for both polls).
- CSS: `.back-link` (44px), 2px `--focus` outline on focused targeted headings, scroll margin on them.
- Three smoke tests added; the final `test_setup_rows` URL assertion now expects `/settings#gmail`.

## Task Commits

1. Task 1 (tracer): `3ed2dd7` feat hash-keeping navigation, `useHashTarget`, Gmail target, `test_setup_deeplink`
2. Task 2 RED: `3a085ce` test failing `test_back_to_setup`
3. Task 2 GREEN: `c7daa62` feat BackToSetup, Profile targets, focus ring CSS
4. Task 3 RED: `5862656` test failing `test_deeplink_targets`
5. Task 3 GREEN: `2da12a1` feat Google sign-in and Questions box targets, Queue hook

## TDD Gate Compliance

Tasks 2 and 3 were committed RED then GREEN; both new tests failed (target heading not focused) before the implementation and passed after. The plan is `type: execute`, so the plan-level gate does not apply.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Section heading not in view above a focused field**
- **Found during:** Task 2 (Phone field under "Your details")
- **Issue:** `scrollIntoView()` on the field puts the field at the top, so the section heading (about 100 to 250 px above) scrolls out of view, contradicting the plan truth that the heading is visible above the focused field. An input `scroll-margin-top` of 48px cannot fix that.
- **Fix:** `useHashTarget` scrolls the target's enclosing `section > h2` into view (the target itself when it is the h2) and focuses with `preventScroll`. `scroll-margin-top` is on `h2[tabindex="-1"]` only.
- **Files modified:** ui/src/router.ts, ui/src/index.css
- **Commit:** c7daa62

**2. [Rule 1 - Test fix] Existing `test_setup_rows` URL assertion**
- **Found during:** Task 1
- **Issue:** It expected `/settings` after clicking Go to Settings: Connect Gmail; the URL is now `/settings#gmail` by design.
- **Fix:** Assertion updated.
- **Commit:** 3ed2dd7

**Total deviations:** 2 auto-fixed. **Impact:** none on scope.

Notes: a hash-only `page.goto` between two hashes on the same page is a native same-document jump (the browser scrolls the field to the top itself), so `test_deeplink_targets` loads each URL via `about:blank`. A person editing only the hash in the address bar gets the browser's native jump (no section title above the field); acceptable.

## Verification

- `npm --prefix ui test`: pass 121, fail 0
- `npm --prefix ui run lint`: exit 0 (the two pre-existing `set-state-in-effect` warnings in `App.tsx`); `npm --prefix ui run build` ok
- `.venv/bin/python api/test_ui_smoke.py`: `ok: 48 tests`

## Known Stubs

None. `/profile#cover-letter` is already linked by Setup; its target id arrives in 07-06 (a missing target is ignored).

## Threat Flags

None. The hash is only passed to `getElementById`; the Back link always points at the fixed `/setup`.

## Self-Check: PASSED

- ui/src/components/BackToSetup.tsx: FOUND
- Commits 3ed2dd7, 3a085ce, c7daa62, 5862656, 2da12a1: FOUND
