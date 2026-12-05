---
phase: 07-first-run-setup-guide
plan: 01
subsystem: api
tags: [flask, sqlite, setup-checklist, watcher]
requires: []
provides:
  - "GET /api/setup and POST /api/setup/skip (8-step first-run checklist state)"
  - "cover_letter and cover_letter_default on profile responses"
  - "SourceAuthError and watcher STATUS auth flag"
affects: [07-03, 07-04, 07-05, 07-06]
tech-stack:
  added: []
  patterns: ["facts-only setup endpoint; wording derived in the UI", "raw settings rows for flags (not DEFAULTS keys)"]
key-files:
  created: [api/setup_state.py, api/test_setup.py]
  modified: [api/app.py, api/sources.py, api/alerts.py, api/watcher.py, api/test_watcher.py, api/test_api.py, .planning/ROADMAP.md]
key-decisions:
  - "Sign-in flag google_signin_done is written lazily by the next /api/setup read after the window closes (D-31), marked with a ponytail comment"
  - "Cover letter on profile responses (not settings) so only test_profile_defaults changed"
  - "setup_skipped and google_signin_done are raw settings rows, so PUT /api/settings rejects them"
requirements-completed: [D-03, D-12, D-13, D-14, D-15, D-16, D-17, D-18, D-19, D-20, D-21, D-25, D-26, D-29, D-30, D-31]
duration: 25 min
completed: 2026-12-05
status: complete
commits: 5
plan_head_before: 8787df68637965c76e7216f83041cea5e3fb48ae
plan_head_after: 282761b99a98b0ccf7626a669eb2bf68ac7e9f75
actuals:
  tokens: 14000
  tasks: 3
  commits: 5
coverage:
  - deliverable: "GET /api/setup reports the 8 steps in order from real state; skip stored; local-only"
    verification:
      - {kind: test, ref: "api/test_setup.py#test_setup_required_steps, test_setup_skip, test_setup_local_only", status: pass}
    human_judgment: false
  - deliverable: "Optional steps (alerts boards, sign-in flag, cover letter, seed-aware answers), no secrets in body, cover letter on profile"
    verification:
      - {kind: test, ref: "api/test_setup.py#test_setup_alert_boards, test_setup_signin_flag, test_setup_cover_letter, test_setup_answers_seed_aware, test_setup_no_secrets", status: pass}
      - {kind: test, ref: "api/test_api.py#test_profile_defaults", status: pass}
    human_judgment: false
  - deliverable: "Rejected Reed key or Gmail App Password becomes a warning via SourceAuthError and STATUS auth"
    verification:
      - {kind: test, ref: "api/test_watcher.py#test_reed_auth_error_sets_auth_flag, test_gmail_auth_error_sets_auth_flag", status: pass}
      - {kind: test, ref: "api/test_setup.py#test_setup_auth_warnings", status: pass}
    human_judgment: false
  - deliverable: "ROADMAP Phase 7 criterion 1 reworded (D-03)"
    verification:
      - {kind: command, ref: "grep 'with Python 3.12 it installs the packages, then opens' .planning/ROADMAP.md", status: pass}
    human_judgment: false
---

# Phase 7 Plan 01: Setup state backend Summary

**One `GET /api/setup` evaluates all 8 first-run steps from real app state, with skip, auth-failure warnings and the cover letter on profile responses.**

## Accomplishments

- `api/setup_state.py`: `setup_state(conn)` returns skipped, browser_found, gmail_address and the 8 steps in D-12 order; only the first four are required.
- `POST /api/setup/skip` stores a `setup_skipped` raw row; `local_only` guards both routes.
- Optional steps: per-board alert flags from `jobs.source`, lazily written `google_signin_done`, non-empty cover letter, answers differing from their seeded default.
- `SourceAuthError` (Reed 401/403, fixed text) with `GmailAuthError` as a subclass; watcher STATUS carries `auth`; the reed and gmail steps add `warning` while done.
- Profile responses carry `cover_letter` and `cover_letter_default`; ROADMAP criterion 1 no longer mentions a browser download.

## Task Commits

1. Task 1 (tracer): `fddb155` feat GET /api/setup and skip route
2. Task 2: `d3d7a16` test (RED), `c71c49b` feat (GREEN)
3. Task 3: `aab1ff5` test (RED), `282761b` feat (GREEN)

## TDD Gate Compliance

Tasks 2 and 3 followed RED then GREEN with separate `test(07-01)` and `feat(07-01)` commits. RED evidence (target test failed on the planned behavior, not on a syntax or import fault): Task 2, `test_setup_alert_boards` raised `KeyError: 'boards'` and `test_profile_defaults` failed its exact-body assertion; Task 3, `test_reed_auth_error_sets_auth_flag` raised `KeyError: 'auth'` and `test_setup_auth_warnings` failed `warning is True`. The plan is `type: execute`, so the plan-level gate does not apply.

## Verification

api 71, watcher 20, gmail 51, details 55, setup 9, core 82 tests all pass; `test_autofill.py` live browser ok. All task acceptance criteria re-run and pass.

## Deviations from Plan

**1. [Rule 1 - Bug] Cover letter test compared the stored letter to the unstripped default**
- **Found during:** Task 2 GREEN
- **Issue:** `save_settings` strips values, so a saved copy of `cover_letter.txt` loses its trailing newline; the test assumed equality.
- **Fix:** the test compares against `default.strip()`. The app was correct.
- **Files modified:** api/test_setup.py
- **Commit:** c71c49b (amended into the Task 2 GREEN commit)

**2. [Process] RED and GREEN commits per TDD task**
Tasks 2 and 3 produced two commits each (plan expected one per task) following the TDD cycle; 5 commits total. Also added an assertion in `test_cv_upload_end_to_end` that the CV upload response carries both cover-letter keys (plan behavior line, no separate test named).

**Total deviations:** 1 auto-fixed (test), 1 process note. **Impact:** none on behavior.

## Known Stubs

None.

## Threat Flags

None. New endpoints are covered by T-07-01..03 and tested (`test_setup_no_secrets`, `test_setup_local_only`, key-free `SourceAuthError`).

## Next Phase Readiness

Ready for 07-02 and the UI plans 07-03..07-06, which read only `GET /api/setup` and the profile response.

## Self-Check: PASSED

Files exist: api/setup_state.py, api/test_setup.py. Commits fddb155, d3d7a16, c71c49b, aab1ff5, 282761b are ancestors of HEAD.
