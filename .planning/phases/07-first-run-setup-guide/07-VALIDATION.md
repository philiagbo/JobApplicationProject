---
phase: "7"
slug: "first-run-setup-guide"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-05"
---

# Phase 7 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Source: 07-RESEARCH.md §Validation Architecture.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Plain-script Python tests (`def test_*` run from `__main__`), `node --test` for `ui/src/lib`, Playwright smoke via installed Chrome/Edge |
| **Config file** | none (`ui/package.json` `test` script) |
| **Quick run command** | `.venv/bin/python api/test_setup.py && npm --prefix ui test` |
| **Full suite command** | `for t in api core watcher gmail details setup autofill; do .venv/bin/python api/test_$t.py; done; npm --prefix ui test; npm --prefix ui run build && .venv/bin/python api/test_ui_smoke.py` |
| **Estimated runtime** | ~5 s quick; a few minutes full |

Baselines (2026-12-05): test_api 71, test_core 82, test_watcher 18, test_gmail 51, test_details 55, test_autofill "live browser: ok", npm test 104 pass.

---

## Sampling Rate

- **After every task commit:** quick run command (< 5 s each)
- **After every plan wave:** all Python test files + `npm --prefix ui test` + `npm --prefix ui run lint`
- **Before `/gsd-verify-work`:** full suite incl. fresh build + smoke green, then the Windows and Mac fresh-clone check (07-07 Task 4)
- **Max feedback latency:** 10 seconds (quick)

---

## Per-Task Verification Map

Filled by the planner per task. Behaviour → test mapping:

| Plan-Task | Behaviour | Decision | Test Type | Automated Command | File Exists | Status |
|-----------|-----------|----------|-----------|-------------------|-------------|--------|
| 07-01-T1 | required steps from real state; skip flag; local-only | D-12..D-17 | unit | `.venv/bin/python api/test_setup.py test_setup_required_steps test_setup_skip test_setup_local_only` | ❌ created by T1 | ⬜ pending |
| 07-01-T2 | per-board alerts, lazy sign-in flag (D-31), cover letter, seed-aware answers, no secrets, profile cover-letter keys | D-18..D-20, D-25, D-26, D-30 | unit | `.venv/bin/python api/test_setup.py test_setup_alert_boards test_setup_signin_flag test_setup_cover_letter test_setup_answers_seed_aware test_setup_no_secrets` | ❌ | ⬜ pending |
| 07-01-T3 | auth errors → STATUS auth → ⚠, clears after good poll | D-21 | unit | `.venv/bin/python api/test_watcher.py` + `api/test_setup.py` | ❌ new cases | ⬜ pending |
| 07-02-T1 | main(): health wait, browser open, already-running; Start.bat static | D-01..D-07 | unit + static | `.venv/bin/python api/test_setup.py test_main_end_to_end test_start_bat_static` | ❌ | ⬜ pending |
| 07-02-T2 | zip include/exclude + CRLF (temp tree); README static | D-23, D-24, D-28 | unit + static | `.venv/bin/python api/test_setup.py test_package_zip test_readme_static` | ❌ | ⬜ pending |
| 07-03-T1 | redirect once at `/`, gate, nav badge, list with statuses | D-08, D-09, D-12, D-27 | smoke | `.venv/bin/python api/test_ui_smoke.py test_setup_redirect test_shell_navigation test_badge_and_unread` | ❌ | ⬜ pending |
| 07-03-T2 | row wording, badge count, needsSetup, first-open, progress, intro | D-10, D-14..D-21, D-29 | unit + smoke | `npm --prefix ui test`; full smoke `ok: 42 tests` | ❌ | ⬜ pending |
| 07-04-T1 | rows, help, links, Go to with data-from | D-10, D-18, D-21, D-22, D-26 | smoke | `api/test_ui_smoke.py test_setup_rows test_setup_redirect` | ❌ | ⬜ pending |
| 07-04-T2 | states, skip, notice, done panels, layout 320 | D-13, D-17 | smoke | `api/test_ui_smoke.py test_setup_states test_setup_layout_320 test_shell_layout_320`; full smoke `ok: 45 tests` | ❌ | ⬜ pending |
| 07-05-T1..T3 | deep link focus, Back to Setup only after a Go to link, every target | D-11, D-26, D-29 | smoke | `api/test_ui_smoke.py test_setup_deeplink test_back_to_setup test_deeplink_targets`; full smoke `ok: 48 tests` | ❌ | ⬜ pending |
| 07-06-T1..T2 | Cover letter section, states, full gate, real zip | D-24, D-25, D-30 | smoke + gate | `api/test_ui_smoke.py test_cover_letter test_cover_letter_states`; full suite; `.venv/bin/python package.py` | ❌ | ⬜ pending |
| 07-06-T3 | superseded by 07-07-T4 (D-37): no zip; one fresh-clone check on Windows and a Mac | — | — | n/a | n/a | superseded |
| 07-07-T1 | Start.command: own folder, python3 3.9+ probe, python.org macOS page + Enter, .venv, pip only on change, offline message, JOBHELPER_OPEN launch; mode 100755, LF | D-34, D-01, D-02, D-04..D-07 | static + real run (temp folder) | `.venv/bin/python api/test_setup.py test_start_command_static test_start_command_run`; `bash -n Start.command` | ❌ created by T1 | ⬜ pending |
| 07-07-T2 | api/static tracked and byte-identical to a temp rebuild of ui/src; fails on an unbuilt edit; package.py gone; Start.bat without archive wording | D-33, D-35 | build compare + static | `.venv/bin/python api/test_setup.py test_ui_build_fresh test_start_bat_static` (prints `ui build: fresh`) | ❌ | ⬜ pending |
| 07-07-T3 | README.md content and fallback-only hints; docs describe a fresh clone | D-36, D-37 | static + grep | `.venv/bin/python api/test_setup.py test_readme_static`; full file `ok: 15 tests` | ✅ rewritten | ⬜ pending |
| 07-07-T4 | Fresh clone on Windows and a Mac end to end; steps ○→✓; ⚠ on bad creds; live links | SC-1, SC-3, SC-4, D-21, D-22, D-32..D-34 | manual (blocking-human) | n/a | n/a | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `api/test_setup.py` — new, same boilerplate as `test_api.py` (temp `JOBHELPER_DB`, runner loop)
- [ ] `ui/src/lib/setup.test.ts` — pure-function tests
- [ ] `api/test_ui_smoke.py` — `fresh()` sets `setup_skipped` (else existing gotos to `/` redirect); add setup tests
- [ ] `.gitattributes` (`*.bat text eol=crlf`) and CRLF normalisation before the static Start.bat test is meaningful

---

## Manual-Only Verifications

| Behavior | Decision | Why Manual | Test Instructions |
|----------|----------|------------|-------------------|
| Start.bat (Windows) and Start.command (Mac) end to end from a fresh clone | SC-1, D-01..D-07, D-32..D-34 | This Mac can't run .bat; a clean Mac and a real Finder double-click need a person | 07-07-PLAN.md Task 4 steps 1–12 |
| Every step goes ○→✓ for real; ⚠ on bad creds; help links and click paths current | SC-3, SC-4, D-21, D-22 | Third-party sites, real accounts | 07-07-PLAN.md Task 4 steps 13–16 (CV-Library/Totaljobs paths are [ASSUMED]) |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 10s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
