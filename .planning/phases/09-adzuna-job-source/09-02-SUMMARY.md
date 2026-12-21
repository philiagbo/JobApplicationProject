---
phase: 09-adzuna-job-source
plan: 02
subsystem: ui
tags: [adzuna, setup, settings, react, credit-link]
requires: [09-01]
provides:
  - "AdzunaConnect: one connect panel used in Setup step 4 and in Settings"
  - "lib/adzuna.ts: splitPaste (8 and 32 hex) and connectedLine"
  - "SourceLabel: the 'Adzuna' credit link (>= 116 x 24 px) on Jobs cards and Apply queue rows"
  - "Setup step 4 'Connect Adzuna' with the sign-up answers table; Gmail is now step 5"
affects: [09-03]
tech-stack:
  added: []
  patterns: ["paste handler on the form, so Field.tsx did not change", "persistent role=status line, focus moved to it after connect"]
key-files:
  created: [ui/src/components/AdzunaConnect.tsx, ui/src/components/SourceLabel.tsx, ui/src/lib/adzuna.ts, ui/src/lib/adzuna.test.ts]
  modified: [ui/src/api.ts, ui/src/components/SetupStep.tsx, ui/src/components/SourceStatus.tsx, ui/src/components/JobCard.tsx, ui/src/components/QueueRow.tsx, ui/src/components/PartialInfoBadge.tsx, ui/src/pages/Setup.tsx, ui/src/pages/Settings.tsx, ui/src/lib/setup.ts, ui/src/lib/setupSteps.ts, ui/src/lib/sources.ts, ui/src/lib/jobText.ts, ui/src/index.css, ui/src/lib/setup.test.ts, ui/src/lib/sources.test.ts, ui/src/lib/jobText.test.ts, api/static, api/test_ui_smoke.py]
key-decisions:
  - "The paste handler sits on the <form>: one onPaste sorts the ID and key wherever they land; a paste holding neither is not touched"
  - "AdzunaConnect reports 'connected' to its page through onChange on load and on every change (via a ref, so the load never reruns)"
  - "The Setup row's status line is one always-present role=status paragraph; focus moves to it after connect and to the ID box after disconnect"
metrics:
  duration: not measured
  completed: 2026-12-21
status: complete
commits: 0
plan_head_before: d6cd5d6f67d6799edf729a73779e1c0e1852dcec
plan_head_after: d6cd5d6f67d6799edf729a73779e1c0e1852dcec
actuals:
  tokens: 40000   # rough chars/4 over the ui/src and test diff
  tasks: 2
  commits: 0      # by instruction: nothing was committed
---

# Phase 9 Plan 02: Adzuna connect screen Summary

**Adzuna connects from Setup step 4 (or Settings) with one paste, a live count, and a credit link on every Adzuna job.**

**The work is NOT committed.** The orchestrator told this run not to stage or commit anything, so `commits: 0` is true and every change sits
unstaged in the working tree (including the rebuilt `api/static`, whose old hashed files show as deleted and the new ones as untracked).

## What was built

- `lib/adzuna.ts`: `splitPaste` finds a standalone 8-hex and 32-hex value; `connectedLine` builds the sentence (place left out when empty,
  singular for 1, "Add a career field..." when there is no field). Unit tests were written first.
- `AdzunaConnect.tsx`: loads `GET /api/adzuna` itself. Two labelled fields, Connect, confirm-before-Disconnect, server messages shown as-is.
  Both boxes are cleared after a good connect. Focus goes to the status line after connect and to the ID box after disconnect.
- `SetupStep.tsx`: Adzuna row shows the lead, steps 1 and 2, a real `<table>` (caption, column headers, row headers), steps 3 and 4 (`<ol start=3>`),
  then the panel in place of the Go to button. The row stays open after connecting. `Setup.tsx` passes `refresh` so the step turns done at once.
- `Settings.tsx`: panel under `<h2 id="adzuna">` after the main form, a hint linking to Setup for the steps, Location hint now "Used when searching
  Reed and Adzuna, ...". `SourceStatus` gets an Adzuna row after Reed.
- `SourceLabel.tsx`: Adzuna is a link to https://www.adzuna.co.uk (new tab, `rel="noreferrer"`, min 116 x 24 px), other sources stay plain text.
  Used in `JobCard` and, for Adzuna jobs only, in `QueueRow`. The swipe card's existing click guard already stops a drag from following it (tested).
- `setup.ts` / `setupSteps.ts`: step 4 title, status lines, target `/settings#adzuna`, Gmail wording now "step 5", "Steps 1, 2 and 5 are needed".
- `PartialInfoBadge`: "Scored on a short snippet only. ..." to match `PARTIAL_CON`.

## Tests (final run)

| Suite | Exit | Result |
|---|---|---|
| lint (`npm run lint`) | 0 | 2 warnings, both in `App.tsx`, both there before this plan |
| type check (`tsc -b --noEmit`) | 0 | clean |
| ui unit tests | 0 | 141 pass (was 130) |
| core / watcher / details / api / gmail / setup | 0 each | 87 / 40 / 61 / 92 / 51 / 15 |
| browser suite (one process, faulthandler wrapper) | 0 | 70 tests (was 62; 8 new) |

New browser tests: `test_adzuna_connect_in_setup`, `_connect_without_career_field`, `_connect_errors`, `_keyboard_only`, `_settings_panel`,
`_setup_layout_320`, `_credit_on_jobs_and_queue`, `_credit_swipe_drag`. `sources.get_json` is faked (anything that is not an Adzuna URL still
reaches the real function, as before), and the Adzuna link is answered by a route in the test, so nothing leaves the machine.

## Existing tests changed

All in `api/test_ui_smoke.py`, because the Setup page now has 9 steps and Gmail moved from step 4 to 5: `test_setup_redirect`, `test_setup_rows`,
`test_setup_deeplink`, `test_setup_states`, `test_setup_layout_320` (also skips the `> a.btn` check for the Adzuna row, which has the panel instead),
`test_cover_letter` and `test_saved_answers` (row numbers 7 and 8 became 8 and 9), `test_jobs_cards_and_details` (the badge tooltip text), and
`setup_all_done` / `setup_required_done` (helper comment; all-done now also connects Adzuna). In `ui/src/lib`: `setup.test.ts` (nine steps, only
cv, look and gmail required, as the API sends them; Reed was wrongly marked required there), `sources.test.ts` (new option), `jobText.test.ts`.

## Deviations from Plan

1. **`jobText.ts` and `sources.ts` names are redundant.** Both already turned an unknown source into "Adzuna" by capitalising it. I added the
   explicit entries the plan asks for, plus tests, but nothing depended on them.
2. **Credit link is 24 px tall, not 23.** "At least 116 x 23" holds, and 24 meets WCAG 2.5.8. It is drawn as a bordered chip with accent-coloured
   underlined text so the box is visible.
3. **The paste handler is on the form, not in `Field`.** No change to `Field.tsx`.
4. **Settings has a link "The steps are in Setup"** (not in the plan), because the Settings panel has no sign-up help of its own.
5. **`SetupStep` gets an `onRefresh` prop** from `Setup.tsx`, which the plan did not list, so the step turns done straight after Connect.
6. **`api/static` is rebuilt but not committed** (instruction). The old hashed bundle files show as deleted and the new ones as untracked.

## Not verified

- No real Adzuna call, no real clipboard: pastes are synthetic `ClipboardEvent`s with the text in them, so Ctrl+V in a real browser was not tried.
- The credit link was never opened against the real adzuna.co.uk (a test route answers it), so only the link, its attributes and size are checked.
- Windows and Python 3.12 were not run (UI only here). Screen reader behaviour is by reading the markup, not by listening.
- The sign-up table's "You can still search for any job" is the spec's wording, but 09-SPEC item 8 says that claim was not confirmed.

## Observed noise

The full browser run printed one logged `sqlite3.OperationalError: no such table: settings` from `GET /api/setup`. It comes from a page left open by
an earlier test polling while the next test's `fresh()` swaps the database. The suite still exits 0; it is the same design that all earlier
Setup tests have, not something this plan added deliberately, but I did not check whether the baseline prints it too.

## Known Stubs

None.

## Threat Flags

None. No new route. The keys live in React state only while the person types, are cleared after a good connect, and are not put in storage, the
URL, the console or an error message (checked by `assert_keys_not_kept` in three tests).

## Self-Check: PASSED

New files exist (`AdzunaConnect.tsx`, `SourceLabel.tsx`, `lib/adzuna.ts`, `lib/adzuna.test.ts`); every suite above was run after the last build.
No commit hashes to check, by instruction.
