---
phase: quick-261121-qy7
plan: 01
subsystem: autofill
tags: [google-signin, browser, settings]
status: complete
requirements: [FILL-01]
key-files:
  modified: [api/browser.py, api/autofill.py, api/app.py, api/test_autofill.py, ui/src/pages/Settings.tsx]
  created: [ui/src/components/GoogleSignin.tsx]
actuals:
  tasks: 2
  commits: 0
---

# Quick 261121-qy7: Sign in to Google button Summary

A Settings button quits the autofill window, opens the same Edge or Chrome on the same profile folder with no debugging port at accounts.google.com, and pauses autofill until that window is closed.

NOT COMMITTED and nothing staged (the user approves every commit). Files changed, left in the working tree on top of the uncommitted 261121-psv changes:

- `api/browser.py`: `_signin` handle, `signin_open()`, `quit_window(pw, profile_dir)`, `open_signin(exe, profile_dir, url)`, `import socket`.
- `api/autofill.py`: `SIGNIN_URL`, `_profile()` (used by `_open_context`), `start_signin(pw)`, the pause in `tick` and `_busy`.
- `api/app.py`: `GET` and `POST /api/browser/google-signin`.
- `api/test_autofill.py`: `FakeProc`, `test_quit_window`, `test_signin_pauses_autofill`, `test_google_signin_endpoint`, `import types`.
- `ui/src/components/GoogleSignin.tsx` (new) and `ui/src/pages/Settings.tsx` (renders it after GmailConnect).
- `api/static/` rebuilt (generated, not tracked).

## Results

- `test_autofill.py` and `test_details.py`: 112 passed (82 s). The three new tests pass.
- `api/test_api.py`: `ok: 64 tests`.
- `api/test_ui_smoke.py`: `ok: 32 tests`.
- `npm run lint`: exit 0, the single existing App.tsx set-state-in-effect warning, nothing from GoogleSignin. `npm run build`: passes (tsc -b included); the bundle contains `google-signin`.
- Gates after the work: `remote-debugging-port` count in browser.py 1 (launch_visible only; 0 in open_signin); the four new defs present; `browser.signin_open` non-comment lines in autofill.py 3; `google-signin` non-comment lines in app.py 2; GoogleSignin in Settings.tsx 2; staged files 0; headless debug browsers running 0.
- Baselines at HEAD matched the plan (port flag 1, new defs 0, GoogleSignin 0, test_api 64).

## Deviations from Plan

- **[Rule 1 - bug in my own test, fixed]** The first run of `test_google_signin_endpoint` hit a `NameError` (missing `import types`) before its `try`, so `autofill.ctx` was not restored and one temp-profile headless Chrome was left running. I ended that one process by PID (temp profile, headless flag), added the import, and re-ran. No leak since.
- `quit_window` also catches `IndexError` (empty port file) alongside OSError, ValueError and Error.

## Not run / notes for the user

- Human check (Settings button, real sign-in with no "This browser or app may not be secure" page, button label "Sign-in window open", autofill resuming after the window closes with Cmd+Q on macOS): NOT run.
- Restart Job Helper first. The running server on 8765 holds the old Python code, so the rebuilt UI shows the button but the POST answers 404 until restart. I did not restart it, and did not touch it or api/data.
- Edge on the Windows target is still to be checked on the target PC.
- Two test_core DNS tests already fail on this Mac and are out of scope.

## Known Stubs

None.

## Self-Check: PASSED
