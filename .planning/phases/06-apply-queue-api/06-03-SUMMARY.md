---
phase: 06-apply-queue-api
plan: 03
subsystem: api
tags: [flask, sqlite, playwright, questions, answers, autofill]
requires:
  - phase: 06-apply-queue-api
    provides: QUEUE_STATUSES, POST /api/jobs/<id>/open, skip (plans 01-02)
provides:
  - unanswered_jobs link table (question, job_id, options, seen_at) with per-job option texts
  - db.record_unanswered(conn, question, options, job_id), db.list_unanswered(conn)
  - GET /api/questions -> [{question, times_seen, options}]
  - POST /api/questions {question, answer} (400 "Type or choose an answer first" for blank)
  - autofill.replan(); answers_post and answers_put call it after a successful save
affects: [06-05]
tech-stack:
  added: []
  patterns:
    - "a question is listed while any queued linked job has no saved answer that maps onto that job's own options"
    - "replan only resets slot.sig and slot.next_sig_at; the browser thread's existing fill pass types the answer"
key-files:
  created: []
  modified:
    - api/db.py
    - api/autofill.py
    - api/app.py
    - api/test_api.py
    - api/test_autofill.py
key-decisions:
  - "unanswered_jobs link table, options per job on the link row (not on unanswered); save_answer and update_answer unchanged and leave the links"
  - "POST /api/questions rejects blank answers then delegates to answers_post; POST /api/answers keeps allowing blank (Phase 3 contract)"
requirements-completed: [QUEUE-02, QUEUE-03]
status: complete
duration: 25min
completed: 2026-11-22
commits: 0
plan_head_before: 89b2d1eb313a0d717bcb937437d3976a73acb611
plan_head_after: 89b2d1eb313a0d717bcb937437d3976a73acb611
actuals:
  tokens: 14000
  tasks: 3
  commits: 0
---

# Phase 6 Plan 03: Questions to Answer API Summary

**Unanswered form questions are now a queue-wide list with each form's own choices (GET /api/questions), and answering one (POST /api/questions) saves it and makes every open tab that asks it fill it in, without touching the person's edits or submitting anything.**

## Performance

- **Tasks:** 3 of 3
- **Files modified:** 5 (api/db.py, api/autofill.py, api/app.py, api/test_api.py, api/test_autofill.py)
- **Commits:** uncommitted (pending user approval); the changes sit in the working tree

## Accomplishments

- `unanswered_jobs` table in SCHEMA (new table, no ALTER; the old `unanswered` table is unchanged, so legacy databases and rollbacks need nothing). `record_unanswered` links a question to a job once, stores options only when they are a list of 1-100 strings of 1-200 characters (else NULL), refreshes `seen_at` and keeps stored options (COALESCE) on a re-record, and raises the legacy `times_seen` column only for a new link or when no job id is given.
- `list_unanswered` joins links to jobs still in `QUEUE_STATUSES`; a link is answered when `core.find_answer` maps a saved answer onto that link's own options; a question is kept while any link is unanswered, offers the options of the latest unanswered link, and orders by count, then last seen, then question text.
- `autofill.replan()` resets every slot's `sig`/`next_sig_at` and sets WAKE; the existing fill pass then fills empty fields, leaving `slot.cleared` and person-filled fields alone.
- Routes: `GET /api/questions`, `POST /api/questions`; `answers_post` and `answers_put` call `replan()` after the save commits.
- All 9 new tests passed on first run; no production fix was needed after writing the tests.

## Task Commits

None made (user approves every commit). Proposed messages:

1. Task 1 (tracer): `feat(06-03): list unanswered questions with their choices and fill answers into open forms` — api/db.py, api/autofill.py, api/app.py, api/test_autofill.py (test_answer_fills_open_form)
2. Task 2: `test(06-03): question list ordering, options bounds, legacy database and save rules` — api/test_api.py (test_record_unanswered_options, test_unanswered_options_column, test_questions_list, test_questions_post_rules)
3. Task 3: `test(06-03): answers reach open and Waiting forms without overwriting the person's edits` — api/test_autofill.py (test_replan_unit, test_answer_keeps_person_edits, test_questions_reopen_not_counted)

Note: the production changes and the tracer test are one change set; the Task 2 and Task 3 commits would contain only tests (plus the replan hook in answers_put, which was written together with Task 1 in app.py).

## Verification

- `api/test_autofill.py` Task 1 pair: ok 2 tests, live browser ok (about 5 s for all five targeted live/unit tests together)
- Task 3 trio (live): passed within the same 4.9 s run
- Full gate: test_core ok 82, test_api ok 71, test_watcher ok 18, test_gmail ok 51, test_details ok 55, test_autofill ok 70 in 102.7 s, live browser ok
- `COUNTS["POST /post"] == 0` asserted in every live test

## Deviations from Plan

- **Test-count wording:** the plan's Task 1 verify expects `ok: 67 tests` from test_api, which holds before Task 2's tests; final count is 71 as the plan states for Task 2. No deviation in behaviour.
- **Sort implementation:** list_unanswered uses three stable sort passes (question, last_seen desc, count desc) instead of one composite key, because last_seen sorts descending and text ascending.
- None otherwise: plan executed as written.

## Known Stubs

None.

## Threat Flags

None. The new endpoints sit behind the existing `local_only` guard (403 asserted); page-supplied options are bounded (T-06-07).

## Self-Check: PASSED

- api/db.py, api/autofill.py, api/app.py, api/test_api.py, api/test_autofill.py modified in the working tree (git status shows ` M`)
- All nine named tests exist and pass; no commits were made by design
