---
phase: 06-apply-queue-api
plan: 05
subsystem: ui
tags: [react, typescript, questions, answers, polling, playwright-smoke]
requires:
  - phase: 06-apply-queue-api
    provides: GET and POST /api/questions (plan 03), Apply queue page and useJobActions (plan 04)
provides:
  - "Questions to answer" box at the top of /queue (radios, select or text box, Save answer)
  - ui/src/lib/queue.ts Question, choiceMode, timesAsked, displayQuestion
  - useJobActions notify(text): a message toast in the shared slot, no Undo
affects: []
tech-stack:
  added: []
  patterns:
    - "drafts and errors kept in one items map keyed by question text; a fresh list drops drafts of questions that left (state adjusted during render, as Queue does for overrides)"
    - "second independent usePoll for questions so one failing endpoint never blanks the other"
key-files:
  created:
    - ui/src/components/QuestionsBox.tsx
  modified:
    - ui/src/lib/queue.ts
    - ui/src/lib/queue.test.ts
    - ui/src/useJobActions.ts
    - ui/src/pages/Queue.tsx
    - ui/src/index.css
    - api/test_ui_smoke.py
key-decisions:
  - "Radios for 1 to 4 options, select for 5 or more, text box for none (UI-SPEC open item 2); text answers are single-line (item 4)"
  - "The posted key is q.question exactly as the API returned it; capitalisation is display only (T-06-16)"
  - "notify reuses the toast slot with failed:true so UndoToast shows no Undo; Toast.job became optional"
requirements-completed: [QUEUE-02, QUEUE-03]
status: complete
duration: 40min
completed: 2026-11-22
commits: 0
plan_head_before: 3318370f42d3620ecd19c564c63a9f6ff8888287
plan_head_after: 3318370f42d3620ecd19c564c63a9f6ff8888287
actuals:
  tokens: 16000
  tasks: 2
  commits: 0
---

# Phase 6 Plan 05: Questions to Answer Box Summary

**The Apply queue page now opens with a "Questions to answer" box: each question the open forms could not answer is listed most-asked first with the form's own choices (radios, select) or a text box, and Save answer posts it so every open form that asks it is filled in.**

## Performance

- **Tasks:** 2 of 2 (Task 1 tracer, Task 2 rules and layout)
- **Files:** 1 created, 6 modified (all in the plan's files_modified)
- **Commits:** uncommitted (pending user approval); the changes sit in the working tree

## Accomplishments

- `QuestionsBox` (108 lines): heading with the true open count, intro hint, one `li.question` form per question; the cap of 5 with "Show 5 more questions"; drafts, `Saving…`, disabled-until-chosen, inline `role="alert"` error with the typed answer kept; focus moves to the next (else previous, else the page h1) question after a save.
- `queue.ts`: `Question`, `choiceMode`, `timesAsked`, `displayQuestion` plus 3 node tests.
- `useJobActions`: `notify(text)`; `Toast.job` optional, `undo` returns early without a job. Jobs page unchanged.
- `Queue.tsx` (140 lines, limit 200): second poll `/api/questions` every 5 s, box above Open now, saved toast, queue and questions refetch on save, stale banner covers either poll, empty state needs no rows and no questions.
- CSS (existing tokens only): `select` joins the text-input rule; `.question`, `.choices`, `.choice`, Save answer full width below 640 px, content width above.
- Smoke: `FAULTS["save_delay"]` and `FAULTS["questions"]` with `db.save_answer` and `db.list_unanswered` wrappers; `test_queue_answer`, `test_queue_questions_rules`, `test_queue_questions_layout_320`.

## Task Commits

Nothing committed (user approves every commit). Proposed messages:

1. **Task 1 (tracer):** `feat(06-05): Questions to answer box on the Apply queue page`
   Files: ui/src/lib/queue.ts, ui/src/components/QuestionsBox.tsx, ui/src/pages/Queue.tsx, ui/src/useJobActions.ts, api/test_ui_smoke.py (test_queue_answer and the shared FAULTS and helpers)
2. **Task 2:** `feat(06-05): question drafts, saving and error states, select and Show 5 more, and 320px layout`
   Files: ui/src/components/QuestionsBox.tsx, ui/src/lib/queue.test.ts, ui/src/index.css, api/test_ui_smoke.py (test_queue_questions_rules, test_queue_questions_layout_320)

Both tasks were built in one working tree and overlap in files, so one combined commit is also reasonable.

## Tests (end-of-phase gate, all run)

- `npm --prefix ui test`: 104 pass, 0 fail (`# Subtest: choiceMode...` present)
- `npm --prefix ui run lint`: 0 errors; 1 warning in App.tsx that predates this plan
- `npm --prefix ui run build`: ok
- `api/test_ui_smoke.py`: `ok: 41 tests`; the three new tests also passed three runs in a row
- `test_core` 82, `test_api` 71, `test_watcher` 18, `test_gmail` 51, `test_details` 55 (live browser ok), `test_autofill` 70 in 101.6 s (live browser ok)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] smoke assertion on saved answers filters starter rows**
- **Found during:** Task 1
- **Issue:** a fresh database holds starter answer rows (blank, or "Prefer not to say"), so `answers == {...}` never held.
- **Fix:** `saved_answers()` returns only rows the person saved (not blank, not "Prefer not to say").
- **Files modified:** api/test_ui_smoke.py

**2. [Rule 1 - Bug in the test plan] select keyboard check uses type-ahead**
- **Found during:** Task 2
- **Issue:** ArrowDown on a closed select does not change its value in headless Chrome on macOS.
- **Fix:** the 40-option select is driven with `keyboard.type("City 3")` (type-ahead), still keyboard-only.

**3. Small differences from the plan text (no behaviour change)**
- The Show 5 more button gets `.queue-list + .btn-secondary` for its top margin rather than a new class.
- Save answer drops its aria-label while saving so the accessible name is the visible `Saving…`.
- The plan listed three smoke tests; the layout test also checks Save answer full width at 320 and a keyboard pick in the select.

## Known Stubs

None.

## Threat Flags

None. Question and option text are React text nodes and option `value`s only; `dangerouslySetInnerHTML` appears nowhere in ui/src (T-06-15). The key posted is the API's string unchanged and `test_queue_answer` checks the stored key (T-06-16). No dependencies added (T-06-SC).

## Not done here

- The end-of-phase human check (9 steps in 06-05-PLAN.md, including the Windows/Edge step) is batched for the person and is not run by this plan.

## Self-Check: PASSED

- Files exist: ui/src/components/QuestionsBox.tsx (new); queue.ts, queue.test.ts, useJobActions.ts, Queue.tsx, index.css, test_ui_smoke.py modified (git status shows them).
- Commits: none by design (no_commit_rule); `commits: 0` is the measured count.
- Acceptance greps: poll line, `notify(`, `choiceMode`, Queue.tsx 140 lines (limit 200), no `dangerouslySetInnerHTML`, select in the text-input rule, the three test functions.
