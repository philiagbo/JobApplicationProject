---
phase: 07-first-run-setup-guide
plan: 02
subsystem: infra
tags: [start-bat, windows, packaging, flask, venv]
requires: ["07-01"]
provides:
  - "Start.bat: Python 3.9+ probe, .venv, pip on requirements change, launch with JOBHELPER_OPEN=1"
  - "app.main(), _up(), _open_when_up(), PORT, HEALTH_POLL_SECONDS, HEALTH_TRIES"
  - "package.py build_zip(out, build=True) and CLI writing dist/JobHelper.zip"
  - "README.txt (6 lines) and .gitattributes (CRLF for *.bat and README.txt)"
affects: [07-03, 07-06]
tech-stack:
  added: []
  patterns: ["testable Python main() holds all launch logic; batch file only detects, installs and launches", "exclude-based zip rule with an exact-member-set test"]
key-files:
  created: [Start.bat, README.txt, .gitattributes, package.py]
  modified: [api/app.py, api/test_setup.py, .gitignore]
key-decisions:
  - "Health wait and browser open run in Python (main()), not batch, so they are tested on this Mac"
  - "Already-running instance: main() only opens the tab (when JOBHELPER_OPEN=1) and returns before watcher/autofill start (D-06)"
  - "Zip test runs against a temporary tree (package.ROOT), so no npm build here; real build and zip are run in 07-06"
requirements-completed: [UI-05, D-01, D-02, D-03, D-04, D-05, D-06, D-07, D-23, D-24, D-28]
duration: 20 min
completed: 2026-12-05
status: complete
commits: 3
plan_head_before: 47db94a316c5465c66b7e327d89fc438074fc945
plan_head_after: 1934938b985994f39034890ab8e89e16597eb673
actuals:
  tokens: 6000
  tasks: 2
  commits: 3
coverage:
  - deliverable: "app.main() opens the browser once /api/health answers; a second start only opens the tab and starts nothing; proxy-proof probe; werkzeug log at WARNING"
    verification:
      - {kind: test, ref: "api/test_setup.py#test_main_end_to_end", status: pass}
    human_judgment: false
  - deliverable: "Start.bat is ASCII, CRLF, with the probe, venv, fc /b marker, single pip install, JOBHELPER_OPEN, plain failure messages; no browser download, no debug variable, no log file"
    verification:
      - {kind: test, ref: "api/test_setup.py#test_start_bat_static", status: pass}
      - {kind: command, ref: "git check-attr eol -- Start.bat README.txt (both crlf)", status: pass}
    human_judgment: true
  - deliverable: "package.py writes the zip with exactly the runtime files (CRLF Start.bat and README.txt), no data, fixtures or caches; README.txt six plain lines; dist/ ignored"
    verification:
      - {kind: test, ref: "api/test_setup.py#test_package_zip, test_readme_static", status: pass}
      - {kind: command, ref: "git check-ignore -q dist/JobHelper.zip", status: pass}
    human_judgment: false
---

# Phase 7 Plan 02: Start.bat, main() and zip packaging Summary

**Double-click `Start.bat` finds Python 3.9+, builds `.venv`, installs only when `requirements.txt` changed and runs the app; `app.main()` opens the browser once healthy, and `package.py` builds a data-free `dist/JobHelper.zip`.**

## Accomplishments

- `Start.bat` (ASCII, CRLF): `py -3` then `python` probe with a version test (Store stub counts as missing), `.venv` creation, `fc /b` against `.venv\requirements.done` (marker copied only after a successful pip), `JOBHELPER_OPEN=1`, goto-label failure paths that each print a plain next step and pause. No browser download, no log file, no debug variable.
- `api/app.py`: `PORT`, `HEALTH_POLL_SECONDS`, `HEALTH_TRIES`, `_up()` (loopback, `ProxyHandler({})`), `_open_when_up()`, `main()`. When already running, `main()` returns before `watcher.start()`/`autofill.start()` so `reset_fill` never requeues a live instance's jobs. werkzeug logger is WARNING unless debugging.
- `package.py`: exclude-based zip (`SKIP_TOP = {"data", "tests", "samples"}`, caches, `test_*`, `.DS_Store`) with `Start.bat` and `README.txt` rewritten to CRLF; refuses to zip without a built UI.
- `README.txt` six plain lines, `.gitattributes`, `dist/` ignored.

## Task Commits

1. Task 1 (tracer): `e426c4c` feat Start.bat and app.main()
2. Task 2: `5c00cc4` test (RED), `1934938` feat (GREEN)

## TDD Gate Compliance

Task 2 followed RED then GREEN. RED evidence: `test_package_zip` failed with `ModuleNotFoundError: No module named 'package'` and `test_readme_static` with `FileNotFoundError: README.txt`, both because the planned files did not exist (not a syntax fault in the tests). The plan is `type: execute`, so the plan-level gate does not apply.

## Verification

`api/test_setup.py` ends `ok: 13 tests`; `api/test_api.py` `ok: 71 tests`; `git check-attr` reports crlf for both files; `git check-ignore -q dist/JobHelper.zip` passes; `py_compile` passes for `app.py` and `package.py`. The tracer feedback gate (auto mode not set; verify is automated-only) was satisfied by the end-to-end test against a real werkzeug server. Real Windows behaviour is the blocking human check in 07-06.

## Deviations from Plan

None - plan executed as written. Process note: Task 2 produced two commits (RED, GREEN), so 3 commits in total.

## Known Stubs

None.

## Threat Flags

None. T-07-05..08 mitigations are covered by `test_start_bat_static` (quoted paths, goto labels, no delayed expansion, one pip install line, no debug variable) and `test_package_zip` (exact member set, no `api/data`).

## Next Phase Readiness

07-03 can import `api/app.py` (the `__main__` block now only calls `main()`). The real `npm` build and zip, and the Windows run, belong to 07-06.

## Self-Check: PASSED

Files exist: Start.bat, README.txt, .gitattributes, package.py. Commits e426c4c, 5c00cc4, 1934938 are ancestors of HEAD.
