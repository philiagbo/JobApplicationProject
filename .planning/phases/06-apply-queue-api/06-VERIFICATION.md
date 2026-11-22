---
phase: 06-apply-queue-api
verified: 2026-11-22T00:00:00Z
status: human_needed
score: 4/4 roadmap success criteria verified (all code-checkable plan truths verified; 6 layout backstop truths and 2 prohibitions routed to human)
covered_files:
  - .planning/phases/06-apply-queue-api/06-01-PLAN.md
  - .planning/phases/06-apply-queue-api/06-01-SUMMARY.md
  - .planning/phases/06-apply-queue-api/06-02-PLAN.md
  - .planning/phases/06-apply-queue-api/06-02-SUMMARY.md
  - .planning/phases/06-apply-queue-api/06-03-PLAN.md
  - .planning/phases/06-apply-queue-api/06-03-SUMMARY.md
  - .planning/phases/06-apply-queue-api/06-04-PLAN.md
  - .planning/phases/06-apply-queue-api/06-04-SUMMARY.md
  - .planning/phases/06-apply-queue-api/06-05-PLAN.md
  - .planning/phases/06-apply-queue-api/06-05-SUMMARY.md
  - api/app.py
  - api/autofill.py
  - api/db.py
  - api/test_api.py
  - api/test_autofill.py
  - api/test_ui_smoke.py
  - ui/src/components/QuestionsBox.tsx
  - ui/src/components/QueueRow.tsx
  - ui/src/lib/queue.ts
  - ui/src/pages/Queue.tsx
  - ui/src/useJobActions.ts
covered_digest: "v3:sha256:d9ff92829edb023205f58abb38a575f49a2d09d34ed1cbc8266a7e1fc60d1479"
behavior_unverified: 0
overrides_applied: 0
unverified_prohibitions:
  - statement: "MUST NOT invent, guess or generate an answer for an unanswered question (06-03, judgment tier)"
    verdict: "NON-AUTHORITATIVE LLM-judge: pass. POST /api/questions only forwards the person's body to save_answer and rejects blank text; no code path generates an answer."
    flag: "unverified-prohibition - human review recommended"
  - statement: "MUST NOT pre-select or suggest an answer in the box (06-05, test tier)"
    verdict: "A smoke test exists in test_ui_smoke.py (41/41 pass); not independently re-read line by line."
    flag: "confirm during the human check below"
human_verification:
  - test: "Open the Apply queue page at 320px wide with a 120-character job title, a 200-character needs-input reason, and a 300-character question label"
    expected: "Everything wraps inside its block, no horizontal scroll, buttons stay 44px, the toast does not cover the last row's buttons (64px bottom padding)"
    why_human: "Layout/visual (06-04 and 06-05 backstop truths); grep cannot see rendering"
  - test: "Questions box with a 40-option select and a 150-character radio label, driven by keyboard only"
    expected: "Select is usable by keyboard, radio label stays fully clickable, page does not scroll horizontally at 320px"
    why_human: "Backstop truths: keyboard and visual behaviour"
  - test: "On the target Windows PC with Edge: queue a job, click Continue applying, close the tab, skip a job with an open tab, then answer a question while a tab for it is open"
    expected: "Tab opens only on queue or Continue; closing a tab leaves the job Waiting; Skip removes the row and closes the tab; answer text appears in the open form and the job turns Ready; nothing is ever submitted"
    why_human: "Real Windows/Edge and real-employer forms; the live tests use a local fixture site on this Mac"
  - test: "Confirm the Questions box shows no pre-selected radio or pre-filled text before the person acts"
    expected: "Nothing chosen or typed until the person does it"
    why_human: "Flagged prohibition (see unverified_prohibitions)"
---

# Phase 6: Apply Queue API Verification Report

**Phase Goal:** The person can manage the Apply queue and resolve unanswered questions through the API
**Verified:** 2026-11-22
**Status:** human_needed
**Re-verification:** No, initial verification

## Goal Achievement

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `GET /api/queue` lists queued jobs with status, and the same queue is there after restart | VERIFIED | `api/app.py:215` `queue_list` returns `db.list_queue` (`db.py:338`): rows `{id,title,company,location,status,reason,open}` for `QUEUE_STATUSES` ordered by `status_changed_at, id`. Queue state is the `jobs.status` column in SQLite, so it persists. `reset_fill` (`db.py:368`) puts filling/ready/needs_input back to queued on start. `test_queue_list` and `test_queue_survives_restart` pass (test_api 71/71, run by me). |
| 2 | API lists unique unanswered questions across the queue, most-seen first | VERIFIED | `GET /api/questions` -> `db.list_unanswered` (`db.py:490`): joins `unanswered_jobs` to jobs still in `QUEUE_STATUSES`, counts distinct jobs, sorts by count desc, last_seen desc, then question. `test_questions_list` passes (ordering, ties, dedupe, drops when job skipped/applied). |
| 3 | Answering saves it and fills it into every open form that asks it | VERIFIED | `POST /api/questions` (`app.py:263`) rejects blank, calls `answers_post` -> `save_answer` (committed) then `autofill.replan()` (`autofill.py:234`) resets every open slot's signature so the next `_step` runs a fill pass. Live test `test_answer_fills_open_form` (run by me, real browser): job goes needs_input -> POST answer -> job turns ready, form value is "No", question leaves the list, `COUNTS['POST /post'] == 0`. `test_answer_keeps_person_edits` and `test_replan_unit` also pass. |
| 4 | Skipping a job drops it from the queue | VERIFIED | `TRANSITIONS["skip"] = (QUEUE_STATUSES, "skipped")` (`db.py:313`); route `job_action` accepts `skip` (`app.py:198`). `_reap` closes the open tab of a job no longer in FILL_STATUSES. `test_skip_applied_undo` (test_api) and live `test_skip_closes_tab` pass. Undo of a skipped job returns it to queued. |

**Score:** 4/4 roadmap truths verified.

### Plan-level truths (spot-verified against code and tests)

| Truth | Status | Evidence |
|-------|--------|----------|
| Queue action opens a tab via request, cap respected, Waiting jobs never auto-open (D-01, D-04, D-06) | VERIFIED (behavioral) | `request_open` / `_take_requests` / `_open_wanted` in `autofill.py:123-260`; live `test_tracer_continue_opens_tab`, `test_cap_waiting` pass |
| Closing tab or window leaves job Waiting, nothing reopens it (D-02) | VERIFIED (behavioral) | `_lost_context`, `_reap` -> `_requeue`; live `test_window_close_stays_waiting` passes |
| Continue applying (`POST /api/jobs/<id>/open`) opens past cap, 404/409/503/502 error mapping, route never touches a Page (D-05, D-07) | VERIFIED (behavioral) | `app.py:222` goes through `browser.submit(open_job)`; `test_continue_opens_past_cap` passes |
| Mark as applied from queue, tab stays open, readable 409 | VERIFIED | `db.py:314, 334`; `test_mark_applied_keeps_tab` passes |
| Question options stored per job, offered to UI; one count per job (D-14) | VERIFIED | `record_unanswered` (`db.py:470`); `test_unanswered_once_per_job`, `test_questions_list` pass |
| Queue page polls every 5 s, two groups, row actions, Skip toast with Undo, Questions box above Open now, drafts survive polls | VERIFIED (code + smoke) | `Queue.tsx` (140 lines), `QueueRow.tsx`, `QuestionsBox.tsx`; `test_ui_smoke` 41/41 (run by me), `npm test` 0 fail, `tsc -b` clean |
| Layout truths marked `verification: backstop` (6 items: 320px wrap, toast padding, 40-option select, 150-char radio label, 300-char question label) | PRESENT_BEHAVIOR_UNVERIFIED -> human | No automated rendering check; routed to human_verification |

### Required Artifacts / Key Links

All plan artifacts exist, are substantive and wired: `list_queue`, `claim_job`, `list_unanswered`, `record_unanswered` (db.py); `request_open`, `open_job`, `replan`, `_open_wanted` (autofill.py); `/api/queue`, `/api/jobs/<id>/open`, `/api/questions` routes (app.py); `Queue.tsx` routed from `App.tsx`; `QuestionsBox` posts `'/api/questions'`. Key links checked by reading the code: `job_action` -> `request_open`; `tick` -> `_open_wanted`; `job_open` -> `browser.submit` -> `open_job`; `_open_job` -> `claim_job`; `answers_post` -> `replan`. Legacy `claim_next`/`COOLDOWN` removed.

### Requirements Coverage

| Requirement | Source Plan | Status | Evidence |
|-------------|-------------|--------|----------|
| QUEUE-01 | 06-01, 06-04 | SATISFIED | SC1; `/api/queue`, survives restart, Queue page |
| QUEUE-02 | 06-03, 06-05 | SATISFIED | SC2; `/api/questions`, Questions box |
| QUEUE-03 | 06-03, 06-05 | SATISFIED | SC3; `POST /api/questions` + `replan`, live test |
| QUEUE-04 | 06-02, 06-04 | SATISFIED | SC4; skip transition and tab close |

No orphaned requirements: REQUIREMENTS.md maps exactly QUEUE-01..04 to Phase 6 and all four are claimed by plans. (REQUIREMENTS.md checkboxes/traceability table still read Pending; the orchestrator should tick them.)

### Anti-Patterns and Probes

No TBD/FIXME/XXX added in phase diff (`778ffcf..HEAD`). No probe scripts declared. "Never click Submit": live tests assert `COUNTS['POST /post'] == 0`; nothing in the phase diff adds a submit click.

### Tests I ran myself

- `api/test_api.py`: ok 71 tests
- `api/test_autofill.py` (11 named queue/answer/skip/cap/submit tests, live browser): ok
- `api/test_ui_smoke.py`: ok 41 tests
- `ui` unit tests: 0 failures; `tsc -b`: clean

### Code review warnings (06-REVIEW.md, 0 critical, 3 warnings): none block the goal

- **WR-01** (answering a listed question overwrites an existing saved answer that did not map onto this form's options): QUEUE-03 behaves as specified; this is a data-quality risk of last-write-wins. Recommend a follow-up (show "will replace saved answer" hint or `has_answer` flag). Not a gap.
- **WR-02** (`_take_requests()` drained, then `_lost_context` early return drops the request): the job stays queued/Waiting and visible in `/api/queue`, and Continue applying recovers it. Narrow race, consistent with D-02 spirit. Recommend putting requests back on that return path. Not a gap.
- **WR-03** (Skip closes an open tab with no confirmation, losing typed input): matches D-15/D-16 as written, but is a possible data-loss surprise. Human decision: confirm Skip when the job is open, or accept as designed.

The 06-REVIEW note about `pytest api` failing is not a defect: these are plain assert scripts, not pytest.

## Human Verification Required

See frontmatter `human_verification`: layout at 320px, keyboard use of the 40-option select, real Windows/Edge run with a real form, and the no-pre-selected-answer prohibition. These are the only open items; no gaps found.

## Gaps Summary

None. All four roadmap success criteria and all four requirements are verified in code and by passing behavioral tests. Status is human_needed only because of backstop (visual) truths, the Windows/Edge check, and the flagged prohibitions.

---

_Verified: 2026-11-22_
_Verifier: Claude (gsd-verifier)_
