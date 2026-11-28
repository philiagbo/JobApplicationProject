---
phase: "06"
slug: "apply-queue-api"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-11-21"
---

# Phase 06 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Source: 06-RESEARCH.md § Validation Architecture.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Plain `assert` scripts run as `python <file> [test names]`; `node --test` for UI units; Playwright smoke script `api/test_ui_smoke.py` |
| **Config file** | none (`ui/package.json` `test` script runs `node --test "src/**/*.test.ts"`) |
| **Quick run command** | `.venv/bin/python api/test_api.py` (~2 s) and `.venv/bin/python api/test_autofill.py <names>` (filtered, 3-20 s) |
| **Full suite command** | `for f in test_core test_api test_watcher test_gmail test_details test_autofill; do .venv/bin/python api/$f.py \|\| exit 1; done && npm --prefix ui test && npm --prefix ui run lint && npm --prefix ui run build && .venv/bin/python api/test_ui_smoke.py` |
| **Estimated runtime** | ~150 seconds (full `test_autofill.py` is ~90 s) |

---

## Sampling Rate

- **After every task commit:** the task's own named tests (each under 30 s; split any live command that goes over)
- **After every plan wave:** `test_api`, `test_core`, the filtered `test_autofill` set, `npm --prefix ui test` and `lint`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 30 seconds per task

---

## Per-Task Verification Map

Filled in by the planner / executor once task IDs exist. Requirement → test map:

Note: `api/test_api.py` has no name filter; it runs every test (~2 s) and prints `ok: N tests` only when all pass. `api/test_autofill.py` and `api/test_ui_smoke.py` accept test names.

| Task | Requirement | Behavior | Test Type | Automated Command | File Exists | Status |
|------|-------------|----------|-----------|-------------------|-------------|--------|
| 06-01 T1 | QUEUE-01 | `GET /api/queue` rows with `status`, `reason`, `open`; survives restart; Continue opens a Waiting job | unit + live | `.venv/bin/python api/test_api.py` (test_queue_list, test_queue_survives_restart) and `.venv/bin/python api/test_autofill.py test_claim_job_guard test_tracer_continue_opens_tab` | ❌ W0 | ⬜ pending |
| 06-01 T2 | D-01..D-04, D-06 | Queue opens tab (also after the sign-in window closes); cap full stays Waiting; closed tab/window/restart opens nothing; browser-missing boundary; rewritten Phase 5 tests | unit + live | `.venv/bin/python api/test_autofill.py test_queue_opens_tab test_cap_waiting test_tab_close_stays_waiting test_window_close_stays_waiting` (+ two more filtered sets in the plan, incl. test_signin_pauses_autofill) | ❌ rewrites | ⬜ pending |
| 06-02 T1 | QUEUE-04, D-15 | Skip drops the job and closes its tab | live | `.venv/bin/python api/test_autofill.py test_skip_closes_tab test_external_skip_closes_tab` | ❌ W0 | ⬜ pending |
| 06-02 T2 | QUEUE-04, D-05, D-07, D-09, D-11, D-16 | Undo → Waiting; applied keeps tab; Continue past cap and fronting; open errors | unit + live | `.venv/bin/python api/test_api.py` (test_skip_applied_undo) and `.venv/bin/python api/test_autofill.py test_open_errors test_continue_opens_past_cap test_continue_fronts_open_tab test_skip_closes_tab test_mark_applied_keeps_tab` | ❌ W0 | ⬜ pending |
| 06-03 T1 | QUEUE-02, QUEUE-03 | Question listed with options; answer fills the open form | live | `.venv/bin/python api/test_autofill.py test_answer_fills_open_form test_form_a_needs_visa` | ❌ W0 | ⬜ pending |
| 06-03 T2 | QUEUE-02, QUEUE-03, D-14 | Ordering, distinct-job count, drops, per-job options (a non-fitting answer keeps the question listed), options bounds, legacy DB, blank 400, commit before replan | unit | `.venv/bin/python api/test_api.py` (test_record_unanswered_options, test_unanswered_options_column, test_questions_list, test_questions_post_rules) | ❌ W0 | ⬜ pending |
| 06-03 T3 | QUEUE-02, QUEUE-03, D-13 | replan unit; person edits kept; Waiting job uses answer; reopen not counted | unit + live | `.venv/bin/python api/test_autofill.py test_replan_unit test_answer_keeps_person_edits test_questions_reopen_not_counted` | ❌ W0 | ⬜ pending |
| 06-04 T1-T3 | QUEUE-01, QUEUE-04 (UI) | Rows, Continue, Skip/Undo, applied confirm, states, 320px | unit + smoke | `npm --prefix ui test` and `npm --prefix ui run build && .venv/bin/python api/test_ui_smoke.py test_queue_page test_queue_skip_undo test_queue_mark_applied test_queue_states test_queue_layout_320` | ❌ W0 | ⬜ pending |
| 06-05 T1-T2 | QUEUE-02, QUEUE-03 (UI) | Questions box, drafts, save states, select/radio/text, 320px | unit + smoke | `npm --prefix ui test` and `npm --prefix ui run build && .venv/bin/python api/test_ui_smoke.py test_queue_answer test_queue_questions_rules test_queue_questions_layout_320` | ❌ W0 | ⬜ pending |
| all live | Never auto-submit | `COUNTS["POST /post"] == 0` in every live test | live | included in each | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] New test functions above in existing `api/test_api.py`, `api/test_autofill.py`, `api/test_ui_smoke.py`
- [ ] ~11 existing live tests encoding cooldown / auto-start rewritten (list in 06-RESEARCH.md)
- [ ] `reset_autofill` clears `REQUESTS`; `demo()` calls `request_open`
- [ ] `ui/src/lib/queue.ts` + `ui/src/lib/queue.test.ts`
- [ ] Confirm `/form_a` visa question's real option list before asserting it

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Continue on an open tab raises the OS window | D-05 | `bring_to_front` only activates the tab; OS window raise is not testable headless | On Windows: open a job, switch to another app, click Continue applying, confirm the browser window comes forward |
| End-to-end queue on the target PC | QUEUE-01..04 | Real Chrome/Edge + Windows | Queue a job (tab opens), close tab (stays Waiting), Continue, answer a question (form fills, nothing submitted), Skip then Undo, restart app (queue intact) |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
