---
phase: 05-autofill-worker
verified: 2026-11-21T00:00:00Z
status: human_needed
score: 6/6 must-haves verified
covered_files:
  - ".planning/phases/05-autofill-worker/05-01-PLAN.md"
  - ".planning/phases/05-autofill-worker/05-01-SUMMARY.md"
  - ".planning/phases/05-autofill-worker/05-02-PLAN.md"
  - ".planning/phases/05-autofill-worker/05-02-SUMMARY.md"
  - ".planning/phases/05-autofill-worker/05-03-PLAN.md"
  - ".planning/phases/05-autofill-worker/05-03-SUMMARY.md"
  - ".planning/phases/05-autofill-worker/05-04-PLAN.md"
  - ".planning/phases/05-autofill-worker/05-04-SUMMARY.md"
  - ".planning/phases/05-autofill-worker/05-05-PLAN.md"
  - ".planning/phases/05-autofill-worker/05-05-SUMMARY.md"
  - "api/app.py"
  - "api/autofill.js"
  - "api/autofill.py"
  - "api/browser.py"
  - "api/core.py"
  - "api/db.py"
  - "api/test_autofill.py"
  - "api/tests/form_a.html"
  - "api/tests/form_b.html"
covered_digest: "v3:sha256:c7f5cda85f84e4d016bb31c040b155482ecbe20864994e92040d2b7f51dce790"
behavior_unverified: 0
overrides_applied: 0
re_verification: false
warnings_recommended_before_ship:
  - "CR-01: native-submit word rule too loose (Send / Apply / Submit anywhere in the submitter text) can mark a job applied on a login wall or filter form; no undo from applied"
  - "WR-02: _lost_context runs before _flush in tick(); a submit and a window close landing in the same tick drops the submit and requeues the job"
human_verification:
  - test: "Run the 13-step end-of-phase demo: `.venv/bin/python api/test_autofill.py --demo` (stop the user's app on port 8765 first; add one real Greenhouse or Lever link for step 9). Steps 1-10 on the Mac with Chrome."
    expected: "Two tabs open on their own (Form A, listing); Form A filled with no outline except a red visa question; bar reads 'Needs your input: Do you require visa sponsorship?' and is not clipped; app clicks Apply once on the listing; after you click Submit yourself the job is applied and answers are captured; board stand-in tab fills nothing and the panel Copy puts text on the clipboard; closing an unsubmitted tab requeues it; Ctrl+C prints 'fixture POSTs: N' where N is your own submit clicks."
    why_human: "Visible window, closed shadow-root bar, real clipboard, real ATS pages and a person's own Submit click cannot be driven or seen from tests."
  - test: "Step 11: `.venv/bin/python api/app.py`, queue a real job from the Jobs page, log in to the site in the autofill window, restart the app."
    expected: "The job refills after restart (D-27) and the login persists through the dedicated browser profile unless the site uses session-only cookies."
    why_human: "Needs a real site login and the user's running app; the demo could not run because an app already holds port 8765."
  - test: "Step 12: confirm a silent pause with no UI signal is acceptable when neither Edge nor Chrome is installed or startable."
    expected: "Jobs stay queued, one warning is logged per attempt, start failures retry every minute."
    why_human: "Product decision, not a code defect."
  - test: "Step 13: repeat steps 1-8 with Edge on the Windows PC."
    expected: "Same behaviour: persistent profile, tab-close detection, bar rendering."
    why_human: "Windows and Edge cannot be exercised on this Mac (RESEARCH Pitfall 9). Record as pending in UAT."
---

# Phase 5: Autofill Worker Verification Report

**Phase Goal:** Queued jobs get their application forms filled from the profile and saved answers, ready for the person to review and submit
**Verified:** 2026-11-21
**Status:** human_needed
**Re-verification:** No, initial verification

The code delivers the goal. All six roadmap success criteria and all six requirement IDs are backed by real code and named tests. Status is `human_needed` only because the plan's own 13-step end-of-phase human check was never run (it needs a display, the clipboard, real ATS pages and a Windows PC). Two review findings (CR-01, WR-02) are real defects in the code. They fall outside the literal must-have text, so I have recorded them as warnings and not as gaps. I recommend fixing them before the phase is relied on.

## Goal Achievement

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | All browser work runs on one dedicated Playwright thread fed by a `queue.Queue`; no cross-thread Playwright calls | VERIFIED | `sync_playwright` is called only in `browser.py:35`, inside the single `"browser"` thread (`browser.py:65`). `autofill.py` has one other thread, `"autofill"` (`autofill.py:724`). It only calls `browser.submit(tick)` (`_drain`, line 699). `_on_call` records state and never calls Playwright. Tests: `test_single_thread_ticks_and_details`, `test_idle_never_starts_browser`, `test_scheduler_fills_on_its_own`. |
| 2 | A local fixture form is filled from profile, saved answers and (if the form has the field) a cover letter | VERIFIED | `_fill_pass` and `plan_field` in `autofill.py`; `api/tests/form_a.html` and `form_b.html` fixtures; `db.cover_letter_text` is shared with `GET /api/jobs/<id>/cover-letter`. Tests: `test_form_a_needs_visa`, `test_form_b_ready`, `test_cover_letter_only_when_field_exists`, `test_plan_field_order`, `test_cv_missing_and_present`. |
| 3 | Each job ends `ready` or `needs_input`; unknown fields are outlined | VERIFIED | `fill_set` is guarded on `FILL_STATUSES`. Red and amber outline logic is in `autofill.js`. `fill_reason` lists at most 3 unfilled required labels. Tests: `test_form_a_needs_visa`, `test_form_b_ready`, `test_reason_first_three`, `test_no_fields_stays_filling`, `test_person_edit_updates_status`. |
| 4 | Up to 5 applications fill at once, each in its own tab; the cap is a setting | VERIFIED | `autofill_tabs` default 5, validated 1 to 10 (`db.py:21-126`). `_start` reads the cap every tick (`autofill.py:198`). `claim_next` claims highest score first. Tests: `test_cap_setting_validation`, `test_cap_live`, `test_claim_order_and_atomic`, `test_tab_close_requeues`. |
| 5 | Person clicks Submit; the app detects it, the job becomes `applied`, typed answers are captured; the app never clicks Submit | VERIFIED (with warnings CR-01, WR-02) | The page script (`autofill.js:209-230`) reports trusted `submit` and `click` events. `_on_call` stores `slot.submitted`; `_flush` runs `_capture` then `_apply`. The only app click in the code is the validated Apply click (`autofill.py:482`), which `_pick_apply` clears. It is never inside a form, never `type=submit`, and its text never matches submit, send, next, continue or save. Test: `test_never_clicks_submit` asserts `COUNTS["POST /post"] == 0`. Other tests: `test_tracer_submit_applied`, `test_capture_rules`, `test_submit_idempotent`, `test_untracked_and_self_click`, `test_false_submit_detection`. |
| 6 | On linkedin.com and indeed.com the app opens the page and shows copy-paste answers instead of filling | VERIFIED | `core.is_board` matches exact host or subdomain only (`core.py:158-166`). `_open_slot` sets `slot.board`; `_step` returns at once for boards (`autofill.py:267`). The `panel` op is gated on `slot.board` and the top frame (`autofill.py:364-367`). Tests: `test_is_board` (test_core), `test_tracer_board_panel`, `test_panel_gate`, `test_board_never_operated`, `test_board_tab_close_requeues`. |

**Score:** 6/6 roadmap truths verified; 0 present-but-behavior-unverified (every state-transition and cleanup truth has a named test; see the caveat under Behavioral Spot-Checks).

### Plan-level must-haves (spot-checked)

| Group | Status | Evidence |
|-------|--------|----------|
| 05-01 requeue on tab or window close, 10-minute cooldown, `_UNCLAIM` retry, startup reset (D-27) | VERIFIED | `_reap`, `_requeue`, `COOLDOWN`, `_unclaim` and `db.reset_fill` (called from `autofill.start`) are all present. Tests: `test_tab_close_requeues`, `test_window_close_requeues_and_relaunches`, `test_startup_reset`, `test_bad_url_not_opened`. |
| 05-01 prohibition: never use the everyday browser profile | VERIFIED | `launch_persistent_context` is used with the dedicated `api/data/browser-profile` folder. `api/data/` is gitignored. |
| 05-02 prohibitions: no guessing, no overwriting filled fields, no password handling | VERIFIED | `autofill.js:5,20`: password is in `SKIP_TYPES` and is never tagged. Fuzzy match threshold and `slot.filled` / `slot.cleared` logic are in place. Tests: `test_plan_field_order`, `test_person_edit_updates_status`. |
| 05-03 Apply, popup adoption, login wall, no-form timeout, multi-page | VERIFIED | `_pick_apply`, `_adopt`, `REASON_LOGIN`, `NO_FORM_SECONDS`. Tests: `test_apply_popup`, `test_login_wall_then_form`, `test_no_form_timeout_then_form`, `test_multipage_never_clicks_next`, `test_pick_apply`. |
| 05-04 binding hardening, bar, DB-error retry | VERIFIED, with WR-01 caveat | `_clean_items` validates payloads. A random per-process binding name is used. `_flush` retries on SQLite error. Tests: `test_payload_validation`, `test_submit_db_error_retries`, `test_bar_ops`, `test_bar_live`. |
| 05-05 board prohibition: never scan, click or fill boards; hand profile data only to the board top frame | VERIFIED, with WR-01 caveat | Board slots return before scan. The panel is gated on `slot.board` and the top frame. The gate is by flag, not by current host (see WR-01). |

### Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| `api/autofill.py` (725 lines) | VERIFIED | Substantive and wired: `autofill.start()` is called at `app.py:342`. |
| `api/autofill.js` (360 lines) | VERIFIED | Loaded as the init script (`JS`) and exposed through `expose_binding`. |
| `api/browser.py` `launch_visible` | VERIFIED | Used by `_open_context`. |
| `api/db.py` (`autofill_tabs`, `fill_reason`, `claim_next`, `fill_set`, `reset_fill`, `record_unanswered`, `cover_letter_text`) | VERIFIED | Present and used by `autofill.py` and `app.py`. |
| `api/core.py` `is_board` | VERIFIED | Used in `_open_slot` (`autofill.py:232`). |
| `api/tests/form_a.html`, `form_b.html` | VERIFIED | Present and used by the fixtures. |
| `api/test_autofill.py` (1672 lines, 52 tests + `--demo`) | VERIFIED | Not imported by `app.py` or `autofill.py` (acceptance criterion). |

### Key Link Verification

| From | To | Status |
|------|----|--------|
| `app.py` job queue action to `autofill.WAKE` / `autofill.start()` | `autofill._loop` | WIRED (`app.py:342`; `test_queue_wakes_autofill`) |
| `autofill._drain` to `browser.submit(tick)` | browser thread | WIRED (`autofill.py:699`) |
| `_open_context` to `expose_binding` + `add_init_script` | page JS to `_on_call` | WIRED (`autofill.py:97-98`) |
| `_fill_pass` to `db.cover_letter_text` | `job_cover_letter` endpoint | WIRED, same function |
| `_open_slot` to `core.is_board` | board panel path | WIRED |

### Data-Flow Trace (Level 4)

| Value | Source | Real data | Status |
|-------|--------|-----------|--------|
| Fill values | `db.get_profile`, `db.list_answers`, `db.cv_file_name`, `db.cover_letter_text` | Yes, SQLite and CV file | FLOWING |
| Job status and reason | `db.fill_set` guarded UPDATE | Yes | FLOWING |
| Panel rows | `_panel` reads profile, answers and cover letter from the DB | Yes | FLOWING |
| Captured answers | `db.save_answer` from `_capture` | Yes | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Core logic incl. `test_is_board` | `.venv/bin/python api/test_core.py` | `ok: 82 tests` | PASS |
| Autofill non-live tests | `.venv/bin/python api/test_autofill.py` | `ok: 52 tests`; the live portion printed `live browser: skipped (Edge or Chrome could not start)` in the verifier's environment | PASS (non-live), live SKIPPED here |
| Live-browser tests (fill, Apply, popup, submit detection, never-click) | orchestrator run on HEAD f1006d5 | Reported `live browser: ok` and all suites green | PASS (reported by orchestrator, not independently reproduced) |

Caveat: the live tests (`test_never_clicks_submit`, `test_tracer_submit_applied`, `test_apply_popup` and others) start with `if not live(): return`. In the verifier's environment they therefore passed vacuously. Their evidence rests on the orchestrator's live run. Review finding IN-01 notes that a machine with no browser would also report green.

### Probe Execution

No probes declared. SKIPPED.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| FILL-01 | 05-01 | One Playwright thread fed by `queue.Queue` | SATISFIED | Truth 1 |
| FILL-02 | 05-02, 05-03 | Form filled from profile, answers and cover letter on fixtures | SATISFIED | Truth 2 |
| FILL-03 | 05-02 | `ready` or `needs_input`, unknown fields outlined | SATISFIED | Truth 3 (WR-05 and WR-06 limit robustness, see below) |
| FILL-04 | 05-01 | Up to 5 concurrent tabs, cap is a setting | SATISFIED | Truth 4 |
| FILL-05 | 05-03, 05-04 | Submit detected, job `applied`, answers captured, never clicks Submit | SATISFIED | Truth 5 (CR-01 and WR-02 are warnings) |
| FILL-06 | 05-05 | LinkedIn and Indeed open with a copy-paste panel | SATISFIED | Truth 6 |

All six IDs appear in the plans' `requirements:` frontmatter and in REQUIREMENTS.md (all marked Complete). REQUIREMENTS.md maps no other ID to Phase 5, so there are no orphans.

### Anti-Patterns Found

No `TBD`, `FIXME`, `XXX`, `TODO` or `HACK` markers appear in the phase's Python, JS or fixture files. The `ponytail:` notes are deliberate and each names a ceiling. The review findings below are the real anti-patterns.

### Review Findings Assessment (05-REVIEW.md, uncommitted)

| ID | Review severity | Verified in code | Does it undermine a must-have? |
|----|-----------------|------------------|--------------------------------|
| CR-01 | Critical | Confirmed. `FINAL_RE.search` accepts "send", "submit" or "apply" anywhere in a native submitter's text (`autofill.py:41-42,317-319`). "Send code", "Apply filters" and a contact form's "Send" all mark the job `applied` and trigger `_capture`. `TRANSITIONS` has no undo from `applied`. | Not the literal must-have. Plan truth 05-04 #25 specifies exactly this rule ("submit, send or apply" with none of the deny words), and SC5 holds when the person submits a real application. It does weaken the intent of the prohibition "MUST NOT mark a job applied for anything but the person's own final submit". It is a correctness and data-integrity risk (irreversible false `applied`, junk learned answers such as OTP codes) and should be fixed. |
| WR-01 | Warning | Confirmed. The panel gate is `slot.board` plus the top frame only. It does not check that the current host is still a board host, and the binding is discoverable on `window`. | Narrows the 05-05 prohibition "MUST NOT hand profile data to any page script except the panel". The prohibition holds for its stated scope (top frame of a tracked board tab) but is weak against third-party scripts on a board page. |
| WR-02 | Warning | Confirmed, and the 05-04 executor's claim is wrong. `tick()` calls `_lost_context(conn)` at line 110, before `_flush` at line 125. The comment at line 125 holds only for the second `_lost_context` call. A submit and a window close delivered in the same tick are lost, and the job is requeued. | Edge case against the idea that a submit is never silently lost. Narrow window, but the consequence is a possible double submission. The fix is one line: `_flush(conn)` before the first `_lost_context`. |
| WR-03 | Warning | Plausible, not independently tested. `chromium_sandbox` is not set in `launch_persistent_context`. | No must-have affected. Hardening. |
| WR-04 | Warning | Confirmed. `_busy()` is outside the `try` in `_drain`, and `_loop` has no guard. | A transient SQLite lock could kill the autofill daemon thread silently. It affects robustness, not the goal as specified. |
| WR-05 | Warning | Plausible. `eligible()` skips elements with no client rects, including hidden `input[type=file]`. | Can leave a required CV unattached while the job goes `ready`. This is a robustness gap in FILL-03 on real ATS forms. Fixtures pass. |
| WR-06 | Warning | Plausible. Substring label match ("email", "phone") hits "Referee email". | Edge case against "never guess": a wrong person's field is silently filled with the applicant's details. |
| IN-01 to IN-04 | Info | Not individually verified | None. |

None of these findings turns a ROADMAP success criterion false, so I have not put them under `gaps:`. CR-01 and WR-02 are the two I recommend fixing before relying on the phase (for example with `/gsd-code-review-fix` or a small gap-closure plan). If you want CR-01 treated as a blocker, switch the status to `gaps_found` and add it as a gap.

### Human Verification Required

1. **13-step demo check** (05-05 Task 2). Steps 1-10 can be done on the Mac. See the frontmatter for details.
2. **Real login persistence (step 11).** Needs the user's app and a real site.
3. **Browser-missing silent-pause decision (step 12).**
4. **Windows and Edge (step 13).** Cannot be done on this Mac. Record as pending in UAT.

### Gaps Summary

There are no must-have gaps. The phase goal is achieved in code: a queued job is claimed, opened in its own tab on the one browser thread, filled from profile, saved answers and cover letter, left `ready` or `needs_input` with outlines, and moved to `applied` only on the person's own submit. Job-board links are opened but never operated, and the panel shows copy-paste answers. What remains is the batched human check and two recommended fixes (CR-01 submit-word rule, WR-02 flush-before-lost-context ordering).

---

_Verified: 2026-11-21_
_Verifier: Claude (gsd-verifier)_
