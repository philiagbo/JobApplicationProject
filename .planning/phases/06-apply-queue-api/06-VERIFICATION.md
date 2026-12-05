---
phase: 06-apply-queue-api
verified: 2026-12-04T19:00:00Z
status: human_needed
score: 4/4 roadmap success criteria verified; all plan truths for 06-01..06-06 verified in code and by passing behavioral tests; 1 real-browser retest (UAT test 4 / G-06-4) and 1 flagged prohibition routed to human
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
  - .planning/phases/06-apply-queue-api/06-06-PLAN.md
  - .planning/phases/06-apply-queue-api/06-06-SUMMARY.md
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
covered_digest: "v3:sha256:956e46f7c043056af6dbb5afcce2a2b0072d967e10d7307ae4cec4efe826a96e"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: 4/4
  gaps_closed:
    - "G-06-4 (code side): a person-opened popup from a scanned page with no form and no password is adopted and filled; clicked_apply resets when the board hands over a fresh employer tab"
  gaps_remaining: []
  regressions: []
unverified_prohibitions:
  - statement: "MUST NOT invent, guess or generate an answer for an unanswered question (06-03, judgment tier)"
    verdict: "NON-AUTHORITATIVE LLM-judge: pass. POST /api/questions only forwards the person's body to save_answer and rejects blank text; no code path generates an answer."
    flag: "unverified-prohibition - human review recommended"
  - statement: "MUST NOT pre-select or suggest an answer in the box (06-05, test tier)"
    verdict: "A smoke test exists in test_ui_smoke.py (41/41 pass, run by me); not independently re-read line by line. UAT test 4 was recorded against the SuccessFactors issue, so this check was never separately confirmed by the person."
    flag: "confirm during the human check below"
human_verification:
  - test: "Retest UAT test 4 on a real SuccessFactors flow (e.g. the career5.successfactors.eu portal from the report) in Chrome/Edge: queue the job, let the app open the listing, click Apply, register or log in on the portal tab, then reach the application form"
    expected: "After you register and log in, the tab you ended up on becomes the job's tab and is filled from profile, CV and saved answers; unanswered questions appear in the Questions box; the job turns Ready; the app never clicks Submit, Next, Continue or Save"
    why_human: "G-06-4 fix is proven only against local fixture pages (/board_emp, /sf_job, /signin_sso) on this Mac in headless Chromium. Real SuccessFactors markup, real redirects and a real login are not reproducible here. NOT marked passed."
  - test: "Open the Questions box with no action taken and look at every radio, select and text input"
    expected: "Nothing is pre-selected or pre-filled until the person acts"
    why_human: "Flagged prohibition (see unverified_prohibitions); never separately confirmed in UAT"
  - test: "Decide on 06-REVIEW.md gap review CR-01 (06-06): on a real SSO-only sign-in page (only 'Sign in with Google/Microsoft' buttons, no password field), click the SSO button while a job is open"
    expected: "The sign-in completes and the job keeps a working tab. Per the review, _adopt adopts the SSO popup and closes its opener, which can break OAuth and, for a job with no board_page, requeue the job with no tab. Either fix before ship (keep the opener open and fall back to it) or accept the ceiling"
    why_human: "Product decision on a documented trade-off (T-06-21); only /signin_sso with a password field is covered by tests, the SSO-only case is not. Review also lists WR-01..WR-03 and IN-01/IN-02 for 06-06 (weak opener/has_form test coverage, stale has_form/started flags)"
  - test: "Side effect check for the accepted ceiling T-06-21 during the real-portal run: open a privacy or help link from a page with no form and no password"
    expected: "Know that such a popup can take the job over and close the old page; Continue applying or the board-tab fall-back recovers it. Decide whether this is acceptable"
    why_human: "Product judgement on a deliberate trade-off (ponytail comment above _adopt)"
---

# Phase 6: Apply Queue API Verification Report

**Phase Goal:** The person can manage the Apply queue and resolve unanswered questions through the API
**Verified:** 2026-12-04
**Status:** human_needed
**Re-verification:** Yes, after gap-closure plan 06-06 (G-06-4), commit e3096e8

## Goal Achievement

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `GET /api/queue` lists queued jobs with status, and the same queue is there after restart | VERIFIED | `queue_list` (`api/app.py`) returns `db.list_queue`; queue state is the `jobs.status` column in SQLite; `reset_fill` returns filling/ready/needs_input to queued on start. `test_queue_list`, `test_queue_survives_restart` pass (test_api ok 71, re-run by me). |
| 2 | API lists unique unanswered questions across the queue, most-seen first | VERIFIED | `GET /api/questions` -> `db.list_unanswered` (count desc, last_seen desc, question). `test_questions_list` passes. |
| 3 | Answering saves it and fills it into every open form that asks it | VERIFIED | `POST /api/questions` -> `save_answer` then `autofill.replan()`. Live `test_answer_fills_open_form` passes in the full test_autofill run (ok 71, re-run by me). |
| 4 | Skipping a job drops it from the queue | VERIFIED | `TRANSITIONS["skip"]` in `db.py`; `_reap` closes the tab. `test_skip_applied_undo`, live `test_skip_closes_tab` pass. |

**Score:** 4/4 roadmap truths verified.

### Plan 06-06 truths (G-06-4), checked against the code at HEAD a3122f2

| Truth | Status | Evidence |
|-------|--------|----------|
| After the Apply tab closes and the slot falls back to the board tab, the next employer popup gets the app's own Apply click and the tab it opens becomes the job's tab | VERIFIED (behavioral) | `_adopt` board branch sets `slot.clicked_apply = False` (`api/autofill.py:412`). `test_popup_after_board_fallback` (re-run by me, live browser): board -> employer popup -> SF tab closed -> fallback to board -> reopened employer popup adopted, ends on `/sf_job` |
| A new tab opened from the job's tab is adopted whoever clicked, once the page is scanned with no form and no password; then filled until ready | VERIFIED (behavioral) | `_adopt`: `if not board and (slot.has_form or slot.pw): return` (`autofill.py:387`), `app_click` only gates the app's own path. Same test: person-clicked `#in` popup reaches `/form_b`, `#fn == "Ada Lovelace"`, status `ready`, old page closed and out of `PAGES` |
| An unscanned page never loses the job to a popup | VERIFIED (behavioral) | `slot.sig is None` gate (`autofill.py:389`); test calls `autofill.replan()` then opens popup `e`, asserts `slots[j].page is d` after one tick, adoption only after the scan |
| No adoption from a page with a form or visible password, blank, board host, or a tab the current tab did not open | VERIFIED (behavioral) | URL guard `core.http_url` / `core.is_board` applies to every non-app_click adoption; `p.opener() == slot.page` check unchanged. Test asserts blank `#share` popup not adopted, `/signin_sso` SSO popup not adopted and left empty. Pre-existing test_board_popup_ignores_others (stranger, other, blank tabs) still passes |
| Never clicks Submit | VERIFIED | Only click in `autofill.py` is the `data-jh-apply` Apply click (`_pick_apply`, line 592); APPLY_RE / APPLY_DENY_RE unchanged by the commit (diff touches only `_adopt`, comments and one reset line). `COUNTS["POST /post"] == 0` asserted in the new test and `test_never_clicks_submit` |
| Existing adoption behaviour still passes (test_apply_popup, board adoption, fall-back, one-shot Apply click) | VERIFIED | Full `api/test_autofill.py`: ok 71 tests in 109.6 s, live browser ok (re-run by me) |
| Debug session Resolution filled in | VERIFIED | Per 06-06-SUMMARY and e3096e8/a3122f2; not re-read in depth, not goal-critical |

06-06 prohibitions: "MUST NOT click Submit/Next/Continue/Save" (test tier) is enforced by `COUNTS["POST /post"] == 0` in two tests plus unchanged `_pick_apply`; "MUST NOT adopt a tab the current tab did not open" (test tier) is enforced by the unchanged `opener()` check and covered by the stranger/other tab assertions. Both resolved.

### Plans 06-01 .. 06-05 truths (carried forward, regression-checked)

| Truth | Status | Evidence |
|-------|--------|----------|
| Queue action opens a tab via request, cap respected, Waiting jobs never auto-open | VERIFIED (behavioral) | `request_open`, `_open_wanted`; live `test_tracer_continue_opens_tab`, `test_cap_waiting` pass in full run |
| Closing tab leaves job Waiting, nothing reopens it | VERIFIED (behavioral) | live `test_window_close_stays_waiting` passes |
| Continue applying opens past cap, error mapping 404/409/503/502 | VERIFIED (behavioral) | `test_continue_opens_past_cap` passes |
| Mark as applied keeps tab, readable 409 | VERIFIED | `test_mark_applied_keeps_tab` passes |
| Question options stored per job; one count per job | VERIFIED | `test_unanswered_once_per_job`, `test_questions_list` pass |
| Queue page polling, two groups, Skip toast with Undo, Questions box, drafts survive polls | VERIFIED (code + smoke) | `test_ui_smoke` ok 41 (re-run by me three times, see warning below) |
| Layout backstop truths (320px wrap, toast padding, 40-option select, 150-char radio label, 300-char question label) | VERIFIED (human) | UAT tests 1 and 2: pass, recorded by the person |
| Windows/Edge queue/close/skip/answer flow | VERIFIED (human) | UAT test 3: pass, recorded by the person |

### Required Artifacts / Key Links

All plan artifacts exist, substantive and wired: `list_queue`, `claim_job`, `list_unanswered`, `record_unanswered` (db.py); `request_open`, `open_job`, `replan`, `_open_wanted`, `_adopt` (autofill.py); `/api/queue`, `/api/jobs/<id>/open`, `/api/questions` (app.py); `Queue.tsx`, `QueueRow.tsx`, `QuestionsBox.tsx`. 06-06 key links: `_step` -> `_adopt` (`autofill.py:355`), `_adopt` board branch -> `_fill_pass` Apply click via `clicked_apply = False` (`:412`, `:581`, `:587`), `_reap` -> `_adopt` fallback unchanged. Gate greps: `slot.has_form or slot.pw` x1, `slot.sig is None` x1, `slot.apply_at is None` x0 in `_adopt`, `def test_popup_after_board_fallback` x1.

### Requirements Coverage

| Requirement | Source Plans | Status | Evidence |
|-------------|--------------|--------|----------|
| QUEUE-01 | 06-01, 06-04 | SATISFIED | SC1 |
| QUEUE-02 | 06-03, 06-05 | SATISFIED | SC2 |
| QUEUE-03 | 06-03, 06-05, 06-06 | SATISFIED in code and fixture tests; real SuccessFactors retest pending (human) | SC3 plus G-06-4 fix |
| QUEUE-04 | 06-02, 06-04 | SATISFIED | SC4 |

06-06 also lists FILL-02 (Phase 5 requirement, outside this phase's IDs; not assessed here). No orphaned requirements: REQUIREMENTS.md maps exactly QUEUE-01..04 to Phase 6 and every one is claimed by a plan. Note: REQUIREMENTS.md checkboxes (lines 60-63) and traceability table (lines 120-123) still read Pending, and ROADMAP.md Phase 6 still says "5/6 plans executed" and unchecked. The orchestrator should update these after the human retest.

### Anti-Patterns and Probes

No TBD/FIXME/XXX in `api/autofill.py`. No probe scripts declared. One deliberate, documented shortcut: `# ponytail:` comment above `_adopt` (T-06-21): any http popup from a page with no form and no password takes the job over and closes that page. Severity: Info, accepted ceiling with stated upgrade path.

### Tests I ran myself (this verification)

- `api/test_autofill.py test_popup_after_board_fallback`: ok 1 test in 13.2 s, live browser ok
- `api/test_autofill.py` (full): ok 71 tests in 109.6 s, live browser ok
- `api/test_api.py`: ok 71 tests
- `api/test_core.py`: ok 82 tests
- `api/test_ui_smoke.py`: ok 41 tests (3 of 4 runs; see warning)

### Warnings (non-blocking)

- **06-06 gap review (06-REVIEW.md, "Gap closure 06-06 review", 1 critical, 3 warnings, 2 info), added during this verification.** I confirmed the code facts behind CR-01: `_adopt` (`autofill.py:387-420`) adopts any scanned, non-board http popup whose opener is the slot page when that page has no form and no password, then calls `old.close()`. An SSO-only sign-in page passes that gate, so the OAuth opener is closed, and `_reap` falls back to the board tab only when `board_page` is set, otherwise `_requeue`. The truth "popups from a login page are not adopted" is therefore proven only for a login page that has a password field (`/signin_sso`). This does not contradict a ROADMAP success criterion or a 06-06 must-have as worded, and it is the documented T-06-21 ceiling, so I did not mark it a gap. It is routed to the person as a decision (human item 3). WR-02 of that review (the test would still pass if the opener check were deleted, and never opens a popup from a page with a form) means two 06-06 prohibitions marked `verification: test` are enforced by code that is intact but not pinned by a failing-if-removed test; treat them as code-verified, test-coverage-weak.

- `test_ui_smoke.py` failed once on my first run (Playwright `to_be_visible` timeout waiting for the toast `Added "Job 4 Analyst" to your Apply queue.`) and passed on the three re-runs. That run directly followed `test_api.py`; it is a likely timing flake. It is unrelated to 06-06 (which touches only `autofill.py` and `test_autofill.py`). Worth hardening the wait, not a gap.
- Original phase review warnings WR-01 (last-write-wins on saved answers), WR-02 (request dropped on `_lost_context` early return), WR-03 (Skip closes an open tab without confirmation) from 06-REVIEW.md remain open; none blocks the goal.
- The behavioral proof for G-06-4 uses local fixtures. That is why status stays human_needed.

## Human Verification Required

1. **Real SuccessFactors retest (UAT test 4, G-06-4).** Test: queue a job on a real SuccessFactors portal, register or log in, reach the form. Expected: the post-login tab is tracked and filled, Questions box shows unanswered questions, job turns Ready, nothing is submitted. Why human: fixtures only; not marked passed.
2. **No pre-selected answer in the Questions box.** Flagged prohibition, never separately confirmed.
3. **Decide on CR-01 / the T-06-21 ceiling** (SSO-only sign-in popup closes its opener) and, if kept, accept or reject it (any popup from a formless, passwordless page takes the job over) after seeing it on a real portal.

## Gaps Summary

None. All four roadmap success criteria and all four requirements are verified in code and by passing behavioral tests, and 06-06's must-haves hold at HEAD. Status is human_needed only because the real-browser SuccessFactors retest has not been done by the person, and one flagged prohibition awaits confirmation.

---

_Verified: 2026-12-04_
_Verifier: Claude (gsd-verifier)_
