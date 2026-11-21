---
phase: "5"
slug: "autofill-worker"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-11-20"
---

# Phase 5 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Plain `assert` scripts run as `python <file>` (project convention) |
| **Config file** | none |
| **Quick run command** | `.venv/bin/python api/test_autofill.py <test names>` (repo root; the runner filters by name) |
| **Full suite command** | `for f in test_core test_api test_watcher test_gmail test_details test_autofill; do .venv/bin/python api/$f.py \|\| exit 1; done` (repo root) |
| **Estimated runtime** | Per task command: see the wall-time table below (all estimated at 2-22 s). Full suite: ~60-90 s (the existing five scripts measured 11 s together on the dev Mac, 2026-11-20; test_autofill.py is the rest) |

Live-browser tests skip (print `skipped`) on `BrowserUnavailable`; tests set `autofill.HEADLESS = True` and `autofill.SIG_SECONDS = 0.2` so a re-plan follows each edit within a tick or two.

### Per-command wall time (estimated before test_autofill.py exists)

Basis: measured on the dev Mac on 2026-11-20, test_details.py runs 55 tests including real headless Chrome launches in 6 s, and test_core, test_api and test_watcher take 1 s each. Assumed for test_autofill.py: shared persistent-context launch ~3 s once per run; a live test ~1-4 s (a 250 ms pump per tick, SIG_SECONDS 0.2, NO_FORM_SECONDS and the cooldown patched where a test waits on them); a unit test under 0.5 s; the scheduler subprocess ~10 s. The runner prints `ok: N tests in S s`. Executors record that measured time for every command in the plan SUMMARY, and split any command over 30 s into a unit and a live command before marking the task done.

| Task | Command(s) | Estimate |
|------|------------|----------|
| 05-01 T1 | tracer · test_details + test_api + test_watcher | ~6 s · 8 s measured |
| 05-01 T2 | 8 tests (scheduler subprocess + cap live) + test_api | ~20 s |
| 05-01 T3 | 4 quick tests · 4 lifecycle/edit live tests | ~13 s · ~21 s |
| 05-02 T1 / T2 / T3 | 2 live · 2 live + test_api · 2 unit + 5 live | ~8 s / ~10 s / ~21 s |
| 05-03 T1 | 4 live | ~15 s |
| 05-03 T2 | unit + popup/login/no-form/typeless · multipage + never-click traps | ~24 s · ~16 s |
| 05-04 T1 | 2 live | ~12 s |
| 05-04 T2 | 8 unit · 3 live | ~2 s · ~22 s |
| 05-04 T3 | 1 unit + 2 live | ~19 s |
| 05-05 T1 | 2 live | ~14 s |
| 05-05 T2 | 1 unit + 2 live + test_core · full suite (phase gate) | ~10 s · ~60-90 s (justified below) |

---

## Sampling Rate

- **After every task commit:** Run that task's `<automated>` command: `test_autofill.py` filtered to the task's own tests (plus a few seconds of other quick scripts where the task can break them)
- **After every plan wave:** Run the full suite command (each plan's `<verification>`)
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 30 seconds per task. One justified exception: 05-05 Task 2's second `<automated>` is the end-of-phase gate and runs the full suite (~60-90 s) once for the whole phase

---

## Per-Task Verification Map

Filled in by the planner/executor per task. Requirement → test map (from RESEARCH.md):

| Requirement | Behavior | Test Type | Test | File Exists | Status |
|-------------|----------|-----------|------|-------------|--------|
| FILL-01 | All Playwright calls on one thread; details fetch interleaves | live | `test_single_thread_ticks_and_details`, `test_scheduler_fills_on_its_own`, `test_idle_never_starts_browser`, `test_details.py` | ❌ W0 | ⬜ pending |
| FILL-02 | Fill from profile, answers, cover letter; `plan_field` order; reaching the form | unit + live | `test_tracer_queue_to_ready`, `test_plan_field_order`, `test_form_a_needs_visa`, `test_form_b_ready`, `test_cover_letter_only_when_field_exists`, `test_tracer_apply_then_fill` | ❌ W0 | ⬜ pending |
| FILL-03 | `ready`/`needs_input` + reason; red/amber outlines; required-only unanswered; outlines follow the person's edits | live | `test_rules_live`, `test_reason_first_three`, `test_unanswered_once_per_job`, `test_cv_missing_and_present`, `test_person_edit_updates_status` | ❌ W0 | ⬜ pending |
| FILL-04 | Tab cap from setting; refill; atomic claim | live + db | `test_cap_live`, `test_cap_setting_validation`, `test_claim_order_and_atomic`, `test_tab_close_requeues` | ❌ W0 | ⬜ pending |
| FILL-05 | Submit detected → `applied` + answers captured; app never submits; false-submit guards; bar ops | unit + live | `test_tracer_submit_applied`, `test_never_clicks_submit`, `test_false_submit_detection`, `test_submit_text_rule`, `test_submit_db_error_retries`, `test_bar_ops` | ❌ W0 | ⬜ pending |
| FILL-06 | Job boards: no fill, copy-paste panel, `needs_input` | unit + live | `test_is_board` (test_core.py), `test_tracer_board_panel`, `test_board_never_operated`, `test_panel_gate` | ❌ W0 | ⬜ pending |
| Security | URL guard, password ignored, login walls, untracked page gets no state | unit + live | `test_bad_url_not_opened`, `test_rules_live` (its "/secret" page: password input never tagged or filled), `test_login_wall_then_form`, `test_untracked_and_self_click`, `test_payload_validation` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

Plan/task to test map (planner, 2026-11-20; revised after plan check). Every task runs `.venv/bin/python api/test_autofill.py <its own test names>` (repo root; heavier tasks split into a unit and a live command, each estimated under 30 s in the table above); the full suite runs once per plan in its `<verification>` and as the 05-05 Task 2 phase gate.

| Task | Tests it adds |
|------|---------------|
| 05-01 T1 (tracer) | `test_tracer_queue_to_ready` |
| 05-01 T2 | `test_scheduler_fills_on_its_own`, `test_cap_setting_validation`, `test_claim_order_and_atomic`, `test_fill_set_guard`, `test_startup_reset`, `test_queue_wakes_autofill`, `test_autofill_not_started_on_import`, `test_cap_live` |
| 05-01 T3 | `test_tab_close_requeues`, `test_window_close_requeues_and_relaunches`, `test_external_skip_closes_tab`, `test_browser_unavailable_keeps_queued`, `test_idle_never_starts_browser`, `test_single_thread_ticks_and_details`, `test_bad_url_not_opened`, `test_person_edit_updates_status` |
| 05-02 T1 (tracer) | `test_form_a_needs_visa` |
| 05-02 T2 | `test_form_b_ready`, `test_cover_letter_only_when_field_exists` |
| 05-02 T3 | `test_plan_field_order`, `test_question_and_display`, `test_rules_live`, `test_cv_missing_and_present`, `test_unanswered_once_per_job`, `test_no_fields_stays_filling`, `test_reason_first_three` |
| 05-03 T1 (tracer) | `test_tracer_apply_then_fill`, `test_listing_boxes_still_apply` |
| 05-03 T2 | `test_apply_popup`, `test_login_wall_then_form`, `test_no_form_timeout_then_form`, `test_multipage_never_clicks_next`, `test_never_clicks_submit`, `test_typeless_apply_button`, `test_pick_apply` |
| 05-04 T1 (tracer) | `test_tracer_submit_applied` |
| 05-04 T2 | `test_capture_rules`, `test_payload_validation`, `test_submit_idempotent`, `test_submit_after_external_skip`, `test_typed_accumulates`, `test_untracked_and_self_click`, `test_submit_text_rule`, `test_submit_db_error_retries`, `test_false_submit_detection` |
| 05-04 T3 | `test_bar_ops`, `test_bar_live` |
| 05-05 T1 (tracer) | `test_tracer_board_panel` |
| 05-05 T2 | `test_is_board` (api/test_core.py), `test_panel_gate`, `test_board_never_operated`, `test_board_tab_close_requeues`; `--demo` harness + end-of-phase `<human-check>` |

---

## Wave 0 Requirements

- [ ] `api/test_autofill.py` — covers all requirements above
- [ ] `api/tests/form_a.html` — name/email/phone/CV, required visa select, no cover-letter field
- [ ] `api/tests/form_b.html` — fuzzy-worded visa question, cover-letter textarea, optional unfilled field
- [ ] Extra fixtures: listing with Apply link (same tab + `target=_blank`), 2-page form, iframe form, login wall, form with `<button type=submit>Apply</button>`, required-empty form
- [ ] Fixture server with POST counter (pattern from `test_details.py`)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Headed fill + person submits | FILL-02, FILL-05 | Needs a person to type and click Submit | Start app, queue fixture jobs, type missing answer, click Submit, confirm `applied` + saved answer |
| Real ATS page, Chrome then Edge on Windows | FILL-01..06 | Target OS/browser not available on dev Mac | Queue one Greenhouse/Lever job on the Windows PC, confirm fill and tab-close requeue |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 60s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
