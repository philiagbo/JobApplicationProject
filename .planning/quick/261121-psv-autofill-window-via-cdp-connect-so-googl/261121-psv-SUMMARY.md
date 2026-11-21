---
phase: quick-261121-psv
plan: 01
status: complete
requirements: [FILL-01]
files_changed: [api/browser.py, api/autofill.py, api/test_autofill.py]
commits: 0
---

# Quick 261121-psv: Autofill window via CDP connect Summary

The autofill window is now Edge or Chrome started as a plain program on the app's own profile folder with `--remote-debugging-port=0`, then attached with Playwright `connect_over_cdp`. This lets Google sign-in work. NOT COMMITTED, per the user's instruction.

## Files changed (uncommitted, unstaged)

- `api/browser.py`: added `_executable()`, `_attach()`, and a new `launch_visible`.
  - `launch_visible` tries to attach to a window already open on the profile.
  - Otherwise it starts the browser with `subprocess.Popen` and polls `DevToolsActivePort` until attached.
  - It raises "Edge or Chrome is not installed" or "Edge or Chrome could not start".
  - The Playwright persistent launch and its sandbox argument are gone.
  - `launch_headless`, `_launch` and the memo are unchanged.
- `api/autofill.py`: `_open_context` also records the browser "disconnected" event in `_ctx_closed`.
- `api/test_autofill.py`:
  - Added `quit_browser` and `teardown_module`.
  - Added `test_find_browser` and `test_attach_to_running_window`.
  - The window-close test now quits the browser.
  - `SCHEDULER_CHILD` quits its browser before exiting.
  - The `__main__` runner calls `teardown_module`.

## Tests

- `test_autofill.py`: 54 passed in 78.41s.
- `test_details.py`: 55 passed in 4.11s.
- Plan grep gates all hold:
  - `connect_over_cdp`: 1
  - `DevToolsActivePort`: 1
  - old persistent launch and sandbox argument: 0
  - `"disconnected"`: 1
  - `teardown_module`: 1
- No headless debug browser was left running after the pytest runs. A leftover appeared in one process check taken right after the `__main__` run and was gone seconds later (slow shutdown).

## Deviations

None.

## Human check (not run)

- The Google sign-in check in the `--demo` window was NOT done here.
- `--demo` needs port 8765, which the user's running Job Helper holds, and the plan forbids stopping it. The user should run this check.
- Edge on Windows is still to be checked on the target PC. This Mac only exercised Chrome.

## Known Stubs

None.

## Self-Check: PASSED
