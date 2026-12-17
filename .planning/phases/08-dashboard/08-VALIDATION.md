---
phase: "8"
slug: "dashboard"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-17"
---

# Phase 8 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Source: 08-RESEARCH.md §Validation Architecture.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Plain-script Python tests (`def test_*`, runner in `__main__`, prints `ok: N tests`); `node --test` for `ui/src/lib`; Playwright smoke through installed Chrome/Edge |
| **Config file** | none (`ui/package.json` `test` script) |
| **Quick run command** | `.venv/bin/python api/test_api.py && npm --prefix ui test` |
| **Full suite command** | `for t in api core watcher gmail details setup autofill; do .venv/bin/python api/test_$t.py \|\| break; done; npm --prefix ui test && npm --prefix ui run lint && npm --prefix ui run build && .venv/bin/python api/test_ui_smoke.py` |
| **Estimated runtime** | ~5 s quick; ~5 min full (autofill ~2 min, smoke ~2 min) |

Run Python test files one at a time as scripts; running every file in one pytest process fails because they share module state.

---

## Sampling Rate

- **After every task commit:** `.venv/bin/python api/test_api.py` (backend) or `npm --prefix ui test` (lib)
- **After every plan wave:** full suite command
- **Before `/gsd-verify-work`:** full suite green, including the whole `api/test_ui_smoke.py`
- **Max feedback latency:** 5 seconds (quick)

---

## Per-Task Verification Map

| Req | Behavior | Test Type | Automated Command | File Exists | Status |
|-----|----------|-----------|-------------------|-------------|--------|
| D-01 | status changes via API each add one event; a refused change (409) adds none | unit | `.venv/bin/python api/test_api.py` (`test_status_events_logged`) | ❌ W0 | ⬜ pending |
| D-01 | `claim_job`, `fill_set` fill statuses and `reset_fill` add none; `fill_set` applied adds one | unit | `.venv/bin/python api/test_autofill.py` | ✅ extend | ⬜ pending |
| D-02 | undo removes the latest event for the undone status | unit | `test_api.py` (`test_status_events_undo`) | ❌ W0 | ⬜ pending |
| D-03 | one-time backfill when the table is empty | unit | `test_api.py` (`test_status_events_backfill`) | ❌ W0 | ⬜ pending |
| D-04/D-05/D-06 | two rolling 7-day windows; avg score of applied, null when none | unit | `test_api.py` (`test_stats_two_weeks`, rewritten stats tests) | ✅ rewrite | ⬜ pending |
| D-11 | `by_source` per week omits zero sources | unit | `test_api.py` | ❌ W0 | ⬜ pending |
| D-07 | `/api/questions?all=1` covers every job status; answered drop off; plain endpoint unchanged | unit | `test_api.py` (`test_questions_all`) | ❌ W0 | ⬜ pending |
| D-10/D-11/D-14 | wording helpers in `lib/dashboard.ts` | unit | `npm --prefix ui test` (`lib/dashboard.test.ts`) | ❌ W0 | ⬜ pending |
| D-15 | `timesAsked` wording | unit | `npm --prefix ui test` (`lib/queue.test.ts`) | ✅ update | ⬜ pending |
| D-08/D-09 | Queue keeps its wording; Dashboard shows Profile gaps, 5 at a time | smoke | `.venv/bin/python api/test_ui_smoke.py test_queue_answer test_dashboard_gaps` | ❌ W0 | ⬜ pending |
| D-10..D-14 | tiles, source table, empty state | smoke | `.venv/bin/python api/test_ui_smoke.py test_dashboard_page test_dashboard_empty` | ❌ W0 | ⬜ pending |
| UI-SPEC | error, stale and 320 px layout states | smoke | `.venv/bin/python api/test_ui_smoke.py test_dashboard_errors test_dashboard_layout_320` | ❌ W0 | ⬜ pending |
| Build | `api/static` matches `ui/src` | unit | `.venv/bin/python api/test_setup.py` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `ui/src/lib/dashboard.test.ts` (with `dashboard.ts`)
- [ ] New tests in `api/test_api.py` (events, undo, backfill, two-week stats, `?all=1`); three stats tests rewritten
- [ ] `api/test_ui_smoke.py`: `FAULTS["stats"]` fault hook, `?all=1` poll helper, `backdate` helper

No framework install needed.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Bar fill colour, dark mode, keyboard-only use in Edge/Chrome/Firefox | UI-SPEC | visual judgement | `.venv/bin/python api/test_ui_smoke.py --serve`, open `/dashboard`, check light and dark, tab through |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
