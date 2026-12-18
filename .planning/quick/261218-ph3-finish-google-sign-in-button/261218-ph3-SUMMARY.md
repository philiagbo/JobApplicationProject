---
status: complete
commits: [80f96e7, 972b2d7]
---

# Quick task 261218-ph3: button to finish Google sign-in

**Cause:** the sign-in step is done when the sign-in browser's process ends. On macOS Chrome keeps running after its last
window is closed, so the step stayed open and autofill stayed paused.

**Change**
- `browser.close_signin()` quits only the process `open_signin` started: SIGTERM on macOS, `taskkill` without `/F` on Windows,
  forced after 10 s. `DELETE /api/browser/google-signin` runs it on the browser thread.
- Settings shows "I've finished signing in" while the window is open. Settings, the Setup step and the "Finish signing in
  first" error say what to do, and that the normal browser can stay open.

**Tests:** all eight Python suites pass on the Mac. `test_ui_smoke.py` failed once on its first full run ("element not found",
test not captured) and then passed 8 full runs in a row, one of them with the processor fully loaded.

On Windows (GitHub runner) `test_autofill.py` passes with both new tests, including one that closes a real Edge window without
forcing it. The first Windows run failed because the test file's `subprocess` stand-in lacked `run`; fixed in 972b2d7.

**Known limit:** a sign-in window left open across an app restart is still not tracked (ponytail note in `open_signin`).
