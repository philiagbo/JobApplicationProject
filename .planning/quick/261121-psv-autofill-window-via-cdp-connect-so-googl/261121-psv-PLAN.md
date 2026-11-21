---
phase: quick-261121-psv
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - api/browser.py
  - api/autofill.py
  - api/test_autofill.py
autonomous: true
requirements: [FILL-01]

estimate:
  tokens: 70000
  raw_tokens: 70000
  tasks: 2
  confidence: low

must_haves:
  truths:
    - "Queuing a job opens the autofill window as a normal Edge or Chrome process (no automation flags, no Playwright launch) on the app's own profile folder, attached over CDP, and the job still reaches ready"
    - "Google sign-in works in the autofill window (human check in the --demo window)"
    - "If the window is already open on that profile (the app restarted), the app attaches to it and does not look for or start another browser"
    - "Quitting Edge or Chrome, or closing the window, puts every unfinished job back in queued (D-03); the next queued job opens a new window"
    - "Apply popup adoption, the page bar binding (WR-01 capture), submit detection and never clicking Submit work as before: the whole test_autofill suite passes"
    - "No Edge or Chrome installed gives 'Edge or Chrome is not installed'; a failed start gives 'Edge or Chrome could not start'; jobs stay queued"
    - "A test run leaves no headless browser running"
  artifacts:
    - path: "api/browser.py"
      provides: "launch_visible starts Edge/Chrome with subprocess and attaches with connect_over_cdp; _executable finds the browser; _attach reads DevToolsActivePort"
    - path: "api/autofill.py"
      provides: "_open_context also records the browser 'disconnected' event in _ctx_closed"
    - path: "api/test_autofill.py"
      provides: "quit_browser helper, teardown_module, test_find_browser, test_attach_to_running_window, window-quit requeue test"
  key_links:
    - from: "api/autofill.py _open_context"
      to: "browser.launch_visible(pw, profile, headless=HEADLESS)"
      via: "unchanged signature; tests patch it with (pw, profile, headless=False)"
    - from: "browser.launch_visible"
      to: "<profile>/DevToolsActivePort -> pw.chromium.connect_over_cdp(ws://127.0.0.1:<port>/devtools/browser/<id>)"
      via: "--remote-debugging-port=0; the browser writes the port and its id into our profile folder"
    - from: "Browser 'disconnected' and context 'close' events"
      to: "autofill._ctx_closed -> _lost_context requeues"
      via: "handlers only append (RESEARCH Pitfall 1)"
---

<!-- planner-discipline-allow: --headless=new -->
<!-- (the zero-count gate on that literal counts running browser processes, not file text; the action must name the flag) -->

<objective>
Start the autofill window as a normal Edge or Chrome program on the app's own profile folder (api/data/browser-profile, D-02) with a remote-debugging port, then attach to it with Playwright's CDP connect. This replaces Playwright's own launch.

Purpose: Google refuses sign-in in today's window because Playwright launches Chrome with automation flags. A browser started as a plain program, then attached to, lets the person sign in with Google (proven by the orchestrator's spike on Chrome 158: navigator.webdriver false, sign-in succeeded).

Output: a changed launch_visible in api/browser.py, one extra event hook in api/autofill.py, and test changes that keep the suite green and leave no headless browser behind.

DO NOT COMMIT. The user approves every commit. Leave all changes in the working tree, and do not run git add, git commit or the gsd commit query. The same goes for the SUMMARY.
</objective>

<execution_context>
@~/.claude/gsd-core/workflows/execute-plan.md
@~/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.claude/CLAUDE.md
@api/browser.py
@api/autofill.py
@api/test_autofill.py

Project rules: Python 3.9 (dev) and 3.12 (target). Ponytail style: stdlib before deps, shortest working diff, a `# ponytail:` comment on every deliberate shortcut. No new dependencies. The app never clicks Submit.

Planner spike (macOS, Chrome 158, Playwright 1.60.0, headless=new, temp profile). These are facts, so do not re-verify them:
- With `--remote-debugging-port=0` the browser picks a free port and writes `<user-data-dir>/DevToolsActivePort`. Line 1 is the port and line 2 is `/devtools/browser/<uuid>`. Attach took 0.5 s.
- `pw.chromium.connect_over_cdp("ws://127.0.0.1:<port><path>")` works. `browser.contexts` has exactly 1 context, and `browser.contexts[0].browser is browser` is True.
- On that context, `expose_binding` plus `add_init_script` apply to new tabs and to a `window.open` popup. An init script that captures the binding and deletes the window global (the WR-01 pattern) still works.
- `context.close()` on the default context only disconnects. The browser keeps running with its tabs, and both the context "close" and browser "disconnected" events fire.
- CDP `Browser.close`, sent through `browser.new_browser_cdp_session()`, quits the browser. Both events fire and `ctx.cookies()` then raises.
- DevToolsActivePort stays on disk after the browser quits. Attaching with that stale file fails with playwright Error. Relaunching on the same profile straight after a quit attached in 0.3 s.
- In headless mode, navigator.webdriver is True. That is a headless trait only; the visible window reports False.

Baselines at HEAD (re-run after the change):
- `grep -v '^\s*#' api/browser.py | grep -c connect_over_cdp` gives 0.
- `grep -c DevToolsActivePort api/browser.py` gives 0.
- The old persistent-context call plus its sandbox argument count 2 lines in api/browser.py.
- `grep -c '"disconnected"' api/autofill.py` gives 0.
- `grep -c 'def teardown_module' api/test_autofill.py` gives 0.
- The headless debug-browser process count gives 0. This is a no-leak regression check, not proof of the deliverable.

A visible Chrome on port 9333 with a scratchpad `cdp-profile` may be running from the orchestrator's spike. Leave it alone: never kill a browser you did not start. The process checks below cannot match it, because it is not headless and its port is not 0.
</context>

<tasks>

<task type="tracer">
  <name>Task 1: End-to-end "queued job opens a normal Edge/Chrome attached over CDP and fills" (one path)</name>
  <files>api/browser.py, api/autofill.py, api/test_autofill.py</files>
  <action>
**api/browser.py.** Add the stdlib imports os and subprocess, and Path from pathlib, in the stdlib block above the playwright import. Do not add a new dependency.

Add these constants next to CHANNELS:
- The Windows browser paths, relative to a root, as tuples of path parts. Edge comes first and Chrome second, matching the CHANNELS order: ("Microsoft", "Edge", "Application", "msedge.exe") and ("Google", "Chrome", "Application", "chrome.exe").
- The Windows root environment variable names: "ProgramFiles(x86)", "ProgramFiles" and "LOCALAPPDATA".
- The two macOS dev paths: "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge" and "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome".
- A poll interval of 0.25 seconds.

Add `_executable()`. It returns the first path that os.path.isfile accepts, as a str, checked in this order:
1. Edge under each root variable that is set.
2. Chrome under each root variable that is set.
3. The macOS Edge path.
4. The macOS Chrome path.

It returns None when nothing exists. Read the roots with os.environ.get at call time, not at import, because the tests swap os.environ. Join the paths with os.path.join so one list works on every OS. Skip Linux, which is not a target.

Add `_attach(pw, profile_dir)`:
- Read the text of `Path(profile_dir) / "DevToolsActivePort"` and unpack it into exactly two whitespace-separated tokens: port and path.
- Return `pw.chromium.connect_over_cdp("ws://127.0.0.1:%d%s" % (int(port), path), timeout=LAUNCH_TIMEOUT_MS).contexts[0]`. That is the default context, which holds the profile's logins.
- A missing file raises OSError. A half-written file raises ValueError. A stale file raises playwright Error, whether the browser has gone or another program now has the port, because the browser id in the path no longer matches.
- Add a one-line comment: connecting to the exact browser id is what makes a stale file harmless.

Rewrite the body of `launch_visible(pw, profile_dir, headless=False)`. Keep that signature, because tests patch it with that shape.
1. Try `_attach` first and fall through on OSError, ValueError or Error. This covers the app restarting while the window stayed open. A second launch on a running profile is handed to the existing process and its port flag is ignored, so starting first could never attach.
2. If `_executable()` returns None, raise BrowserUnavailable("Edge or Chrome is not installed"). Keep that wording. Do not memoise it like `_launch` does: a file check is cheap, and an install then works without a restart.
3. Start the browser as a plain program with subprocess.Popen. The argument list is the exe, "--user-data-dir=" plus str(profile_dir), "--remote-debugging-port=0", "--no-first-run" and "--no-default-browser-check". Add "--headless=new" only when headless is true (the tests), and end with "about:blank". Send stdout and stderr to subprocess.DEVNULL.
   - Pass no automation flags and no sandbox argument (a normal launch is sandboxed by default), and do not use any Playwright launch API. This is the whole point of the change.
   - Port 0 lets the browser choose a free port and record it in our own profile folder. A fixed port could collide with another program, and the tests' headless browser and the person's window would then share it.
   - Chrome 136+ refuses remote debugging on the default profile. This is our own folder (D-02), so it is allowed.
   - If Popen raises OSError, raise BrowserUnavailable("Edge or Chrome could not start").
4. Call `_attach` every poll interval until LAUNCH_TIMEOUT_MS has passed, swallowing the same three exceptions. On timeout, raise BrowserUnavailable("Edge or Chrome could not start"). Do not kill the process on timeout: a slow first start gets attached by step 1 on the next tick.
5. Never terminate the browser. A Playwright disconnect leaves the window open, and leaving it open when the app exits is accepted.

Write a docstring for launch_visible. It is the autofill window: Edge or Chrome started as a normal program so Google allows sign-in, on its own profile folder (D-01, D-02), and attached over CDP.

Put a `# ponytail:` comment at the Popen. The debugging port listens on 127.0.0.1 only, but while the window is open any program on this PC can drive that browser and its signed-in sessions. The port is random and written only into the app's profile folder. Accepted for a single-user PC, with no upgrade needed unless the PC is shared.

Delete the old Playwright persistent-context call and its sandbox argument (current lines 96-97). In the `_launch` docstring, replace "the one channel loop behind both launchers" with wording that it now serves launch_headless only. The headless details path, `_launch`, CHANNELS, MISSING_MARKS and the `_unavailable` memo stay as they are (Phase 4 D-15).

**api/autofill.py, `_open_context`.** Keep every line. Next to the existing context "close" handler, add `c.browser.on("disconnected", lambda _b: _ctx_closed.append(True))`, with a short comment. When the browser is attached rather than launched, the context close may not fire when the person quits Edge or Chrome, but the disconnect does. Both handlers only record (Pitfall 1). `_lost_context` already clears the list, so a double record is harmless.

expose_binding, add_init_script, set_default_timeout and the "page" handler stay on the context unchanged. The spike showed they still reach new tabs and the Apply popup. Nothing else in autofill.py changes. The tick's liveness check (ctx.cookies raises once the window is gone) stays, and closing the last tab still requeues through `_reap` as today.

**api/test_autofill.py.** Attaching instead of launching means a Playwright disconnect no longer ends the browser, so the tests must quit what they start.
- Add `quit_browser(ctx)` near the other helpers. It sends CDP Browser.close for that context's browser on the browser thread: submit a lambda that calls `ctx.browser.new_browser_cdp_session().send("Browser.close")`, then `.result(30)`. Give it a one-line docstring: quitting the browser like the person closing it, because over CDP a disconnect alone leaves it running.
- Add a module-level `teardown_module()`. pytest calls it once after this file's tests. If LIVE["state"] and autofill.ctx is not None, call quit_browser(autofill.ctx) and swallow autofill.Error (already gone).
- In the `__main__` runner, call `teardown_module()` after the test loop and before the "ok:" print.
  </action>
  <verify>
    <automated>cd api && ../.venv/bin/python -m pytest test_autofill.py -q -k "tracer_queue_to_ready or browser_unavailable or idle_never or apply_popup or bar_live" && ../.venv/bin/python -m pytest test_details.py -q -k "channel_order_and_memo or transient_browser_failure" && cd .. && test "$(grep -v '^\s*#' api/browser.py | grep -c connect_over_cdp)" -ge 1 && test "$(grep -c DevToolsActivePort api/browser.py)" -ge 1 && test "$(grep -v '^\s*#' api/browser.py | grep -c -e launch_persistent_context -e chromium_sandbox)" = 0 && test "$(grep -v '^\s*#' api/autofill.py | grep -c '"disconnected"')" = 1 && test "$(grep -c 'def teardown_module' api/test_autofill.py)" = 1 && test "$(ps -axo command | grep -e '--remote-debugging-port=0' | grep -v -e '--type=' -e grep | grep -c -e '--headless=new')" = 0</automated>
    <human-check>Stop any running Job Helper, because port 8765 must be free. Run `.venv/bin/python api/test_autofill.py --demo` from the repo root. Check that:
1. A Chrome window opens on its own and the fixture tabs fill. There is no "controlled by automated test software" bar.
2. In a new tab, https://accounts.google.com lets you sign in, with no "This browser or app may not be secure" page.
3. Closing an unsubmitted tab lists that job under `curl -s 'http://localhost:8765/api/jobs?status=queued'`.
Press Ctrl+C to stop. Edge on the Windows target cannot be checked on this Mac. Record that in the SUMMARY as a check for the target PC.</human-check>
  </verify>
  <done>
- The listed tests pass, including the end-to-end tracer: queue, then the window starts as a plain process and is attached over CDP, then the form fills and the job is ready. The launch_headless tests in test_details still pass.
- api/browser.py has no Playwright persistent launch and no sandbox argument.
- autofill.py has exactly one "disconnected" hook.
- No headless debug browser is left running.
- The human check (Google sign-in in the demo window) is reported in the SUMMARY.
  </done>
</task>

<task type="auto">
  <name>Task 2: Window quit, attach-to-running, browser lookup and no-leak tests; whole suite green</name>
  <files>api/test_autofill.py</files>
  <action>
All edits are in api/test_autofill.py. Use the existing helpers patched, raises, live, fresh, BASE and urlsplit, plus quit_browser from Task 1.

1. **`test_window_close_requeues_and_relaunches`.** Replace the line that closes `autofill.ctx` through the browser thread with `quit_browser(autofill.ctx)`, keeping `old = autofill.ctx` before it and every assertion after it.
   - Why: over CDP a context close only disconnects. The old headless browser would keep running, and because each test's profile folder differs, it would never be reused.
   - Quitting is what the person closing the window does on Windows, and it exercises the new disconnect hook. The relaunch that follows starts a fresh browser in this test's profile folder.

2. **New non-live `test_find_browser`.** It needs no browser.
   - Under a tempfile.mkdtemp root, create an empty file at os.path.join(root, "Google", "Chrome", "Application", "chrome.exe"). Use os.makedirs, then open it for writing.
   - Inside `patched(os, "environ", {"ProgramFiles": root})`, assert `browser._executable()` equals that chrome path.
   - Under a second temp root, create os.path.join(root2, "Microsoft", "Edge", "Application", "msedge.exe").
   - Inside `patched(os, "environ", {"ProgramFiles": root, "LOCALAPPDATA": root2})`, assert `_executable()` returns the Edge path. Edge wins over Chrome whatever the root, matching CHANNELS.
   - These pass on macOS too, because the Windows roots are checked before the /Applications paths.
   - Then, inside `patched(browser, "_executable", lambda: None)`, call `browser.launch_visible(None, Path(tempfile.mkdtemp()), headless=True)`. Assert it raises BrowserUnavailable whose str is exactly "Edge or Chrome is not installed". Use try/except, because the raises helper does not return the exception. Passing None for pw is safe: the empty folder has no DevToolsActivePort, so the attach attempt fails reading the file before it touches Playwright.

3. **New live `test_attach_to_running_window`.** Start with fresh(), then `if not live(): return`.
   - Make a profile folder: Path(tempfile.mkdtemp()) / "browser-profile", then mkdir.
   - `first = browser.submit(lambda pw: browser.launch_visible(pw, profile, headless=True)).result(60)`.
   - Then, in try/finally:
     - Open a page in `first` and goto BASE + "/simple" on the browser thread.
     - Inside `patched(browser, "_executable", lambda: None)`, get `second` the same way. A real start would raise "not installed" there, so getting a context proves it attached to the running browser without looking for one.
     - Assert `second.browser is not first.browser`.
     - Assert that "/simple" is among the `urlsplit(p.url).path` of `second.pages`, read on the browser thread. That proves it is the same browser process.
   - In the finally, call quit_browser(first), which ends the process for both connections.

4. **SCHEDULER_CHILD.** Add browser to its import line. Right before the success `os._exit(0)`, after the prints and flush, quit the child's browser on the browser thread: `browser.submit(lambda pw: autofill.ctx.browser.new_browser_cdp_session().send("Browser.close")).result(30)`. Otherwise every run leaves the child's headless browser behind. Leave the failure path as is.

Do not change any other test. If a test fails, find the root cause in Task 1's code and fix it there; do not loosen an assertion. If the leak check finds headless debug browsers left by an earlier crashed run, end only those. They are the processes whose command line has both "--remote-debugging-port=0" and "--headless=new" and a temp-folder profile. Then rerun the check.
  </action>
  <verify>
    <automated>cd api && ../.venv/bin/python -m pytest test_autofill.py -q && cd .. && test "$(ps -axo command | grep -e '--remote-debugging-port=0' | grep -v -e '--type=' -e grep | grep -c -e '--headless=new')" = 0</automated>
  </verify>
  <done>
- The whole test_autofill suite passes, with the 2 new tests included.
- The window-quit test requeues both jobs with an empty reason and relaunches.
- test_find_browser proves Edge is found before Chrome and that "not installed" is raised.
- test_attach_to_running_window proves a second launch attaches without looking for a browser.
- After the run, no headless debug browser is left. The two test_core DNS failures are unrelated and are not part of this check.
  </done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| local process -> browser debugging port | Any program on the PC can reach 127.0.0.1:<port> while the window is open |
| profile folder file -> app | DevToolsActivePort is read from api/data/browser-profile and used to build a loopback URL |
| environment -> executable path | ProgramFiles / LOCALAPPDATA decide which msedge.exe / chrome.exe is started |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-psv-01 | Elevation of privilege | api/browser.py launch_visible debugging port | medium | accept | Loopback only (Chrome's default bind), random port (0) recorded only in the app's profile folder. A process running as the same user can already read that profile. Documented in a `# ponytail:` comment. Single-user local PC per CLAUDE.md. |
| T-psv-02 | Spoofing | api/browser.py _attach | low | mitigate | Connect to the exact ws://127.0.0.1:<port>/devtools/browser/<id> from DevToolsActivePort. A stale file whose port another program now uses fails the handshake, because the id differs. The host is hard-coded 127.0.0.1, and only the port int and path come from the file. |
| T-psv-03 | Tampering | api/browser.py _executable | low | accept | Fixed vendor paths under the standard install roots. Planting a fake exe in LOCALAPPDATA needs the same user's rights, which could already run anything. |
| T-psv-04 | Tampering | autofill never-submit guarantee | high | mitigate | Only the launch changes. _fill_pass, _pick_apply and the submit rules are untouched. The whole test_autofill suite (test_never_clicks_submit, test_multipage_never_clicks_next) must pass in Task 2. |
| T-psv-SC | Tampering | npm/pip/cargo installs | high | accept | No package installs in this plan (stdlib subprocess/os/pathlib only). |
</threat_model>

<verification>
- `cd api && ../.venv/bin/python -m pytest test_autofill.py -q` passes. Two test_core DNS tests already fail on this machine and are out of scope.
- `cd api && ../.venv/bin/python -m pytest test_details.py -q -k "channel_order_and_memo or transient_browser_failure"` passes, so the headless details path is unchanged.
- The grep gates in Task 1 hold. No headless debug browser is left after the run.
- Human check: Google sign-in works in the --demo window.
- `git status` shows only api/browser.py, api/autofill.py, api/test_autofill.py and the new SUMMARY as changed or untracked, on top of the files already modified before this task. Nothing is committed.
</verification>

<success_criteria>
- The autofill window is a normal Edge or Chrome process on api/data/browser-profile, attached with connect_over_cdp. Google sign-in works there.
- A restart with the window open attaches to it. Quitting the browser or closing tabs requeues unfinished jobs (D-03). BrowserUnavailable messages are unchanged.
- Full test_autofill suite green, with no leaked headless browsers. No new dependencies. The code runs on Python 3.9 and 3.12.
- No commits were made. The changes wait for the user's approval.
</success_criteria>

<output>
Create `.planning/quick/261121-psv-autofill-window-via-cdp-connect-so-googl/261121-psv-SUMMARY.md` when done. Include:
- the human-check result
- the note that Edge on Windows is still to be checked on the target PC
- the test counts

Do not commit it or any code: the user approves every commit.
</output>
