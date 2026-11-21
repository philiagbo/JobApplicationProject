---
phase: 05-autofill-worker
reviewed: 2026-11-21T00:00:00Z
depth: standard
files_reviewed: 10
files_reviewed_list:
  - api/app.py
  - api/autofill.js
  - api/autofill.py
  - api/browser.py
  - api/core.py
  - api/db.py
  - api/test_autofill.py
  - api/test_core.py
  - api/tests/form_a.html
  - api/tests/form_b.html
findings:
  critical: 1
  warning: 6
  info: 4
  total: 11
status: issues_found
---

# Phase 5: Code Review Report

**Reviewed:** 2026-11-21
**Depth:** standard
**Files Reviewed:** 10
**Status:** issues_found

## Summary

Reviewed the Phase 5 diff since 8da317b. Python 3.9 compatibility is clean: type comments instead of annotations, no `match` statement, no `X | Y` unions, and the only newer syntax is the walrus operator (3.8+). Race-free claiming holds: one claimer thread, a guarded `UPDATE ... WHERE status='queued'`, and `fill_set` guarded on `FILL_STATUSES`. Playwright is only called from the browser thread. The `_on_call` handler records state and never calls Playwright. The autofill thread only queues ticks.

The app's own clicks are limited to the validated Apply click (`_pick_apply`, never inside a form, never `type=submit`) and Playwright `check()` on radios and checkboxes. Nothing in the Python or JS code can click Submit. `_act` addresses fields by integer tag only.

The main problem is the submit-detection word list. It is too loose, so ordinary non-final forms (login "Send code", "Apply filters") mark a job `applied` and learn junk answers. There are also gaps around binding exposure, the browser sandbox, the autofill thread's liveness, and a lost-submit ordering bug.

I ran `pytest test_autofill.py test_core.py` once. The pytest summary line was lost in the background output, so I did not confirm pass/fail.

## Critical Issues

### CR-01: Any form submit worded "Send" / "Submit" / "Apply" marks the job applied (login walls, filters, chat widgets)

**File:** `api/autofill.py:42-44, 317-319, 361-363` (listeners in `api/autofill.js:209-211`)
**Issue:** `_is_final` accepts any trusted native `submit` event whose submitter text contains the word submit, send or apply, with none of next, continue, save, back or previous. The listener is installed in every frame, including cross-origin iframes. `test_submit_text_rule` confirms that "Apply" and "Send" alone count as final. Realistic false positives:
- A login or create-account wall (D-08) with a "Send me a code" or "Send magic link" button.
- A listing page with an "Apply filters" or "Apply" form.
- A "Send" button in an embedded chat or newsletter form.
- A "Submit" button on a contact form or captcha.

Each one sets `slot.submitted`. `_flush` then writes `applied` via `fill_set`. There is no undo from `applied`, since `TRANSITIONS["undo"]` only accepts dismissed or queued. The slot is also marked done, so the job is never filled again.

`_capture` also saves any red or amber field the person typed on that page as a learned answer. That includes OTP codes, emails typed on a login wall, and search text, which are then reused as autofill answers.

**Fix:** Tighten the rule so a native submit counts only when the page looks like the application form:
```python
def _is_final(text):
    t = " ".join(text[:MAX_TEXT_CHARS].split()) if isinstance(text, str) else ""
    return (re.fullmatch(r"(submit|send|apply)( (my|your|the))?( (application|form|now))*", t, re.I) is not None
            and not NOT_FINAL_RE.search(t))
```
Additionally require `slot.has_form` and not `slot.pw` at the time of the report, and ignore reports from frames other than the one that produced the scanned form. At minimum, drop bare "Apply" and "Send" from the native-submit rule, as the click rule already does. Add tests: "Send code" and "Apply filters" must not apply.

## Warnings

### WR-01: The page-callable binding lets any script read the person's profile and answers, and write job state

**File:** `api/autofill.py:346-379`, `api/autofill.js:161-169`
**Issue:** The `ponytail:` note says a hostile page could only mark its job applied or add a learned answer. It misses that `panel` returns the full profile (name, email, phone, LinkedIn, skills), every saved answer and the cover letter. It does so to any script in the top frame of a job-board tab. The gate is only `slot.board` plus a top frame. The binding is `window[BINDING]`, found with `Object.getOwnPropertyNames(window)`. Board pages run third-party ad and tracking scripts. A board tab also keeps `slot.board` after the person navigates it elsewhere. Saved answers can include salary, visa status, right-to-work and similar. `state` also leaks the job title to cross-origin iframes. The init script runs in every frame, so ad iframes can call `applied` and `save` as well.
**Fix:** The init script runs before page scripts, so capture the binding once and remove the global:
```js
const nativeCall = window["__JH__"];
try { delete window["__JH__"]; } catch (e) {}
function call(op, payload, text) {
  if (typeof nativeCall !== "function") return Promise.resolve(null);
  ...nativeCall(op, ...)
}
```
Verify the delete works in Playwright's binding install order. Also restrict `panel` to frames whose host is still a board host (`core.is_board`) and send nothing to third-party frames.

### WR-02: A submit seen in the same tick as a window close is dropped and the job is requeued

**File:** `api/autofill.py:108-111, 142-151`
**Issue:** `tick()` calls `_lost_context(conn)` at line 110, before `_flush`. The comment at line 125 says the flush happens "before a closed window could requeue it". That holds only for the second `_lost_context` call at line 126. If the `close` event and a `submit` or `applied` report both arrive during `_step`'s evaluate calls, the next tick's first `_lost_context` runs first. It runs `_requeue(conn, slot)` for a slot with `submitted` still pending. The application is then lost, no answers are learned, and the job refills after the cooldown. The person may then submit the same application twice.
**Fix:** In `tick`, call `_flush(conn)` before the first `_lost_context(conn)`. Alternatively, make `_lost_context` call `_flush` itself.

### WR-03: The visible, long-lived browser is launched with Playwright's default `--no-sandbox`

**File:** `api/browser.py:94-97`
**Issue:** Playwright's `chromium_sandbox` option defaults to false, which adds `--no-sandbox`. Previously this affected a short-lived headless fetch. Now a headed persistent profile with logged-in sessions stays open for hours and visits arbitrary employer and ATS sites. The persistent profile makes a renderer escape much more valuable.
**Fix:**
```python
pw.chromium.launch_persistent_context(str(profile_dir), channel=channel, headless=headless,
    no_viewport=True, chromium_sandbox=True, timeout=LAUNCH_TIMEOUT_MS)
```

### WR-04: The autofill thread can die silently on a transient DB error

**File:** `api/autofill.py:689-714`
**Issue:** `_busy()` is called outside the `try` in `_drain`, and `_loop` has no guard. An `sqlite3.OperationalError` (locked database during a watcher write) from `db.connect()` or `next_queued_id` kills the daemon thread. Flask keeps serving, and queued jobs never fill until the app restarts. The `_flush` ponytail comment argues against exactly this failure mode.
**Fix:**
```python
def _loop():
    while True:
        WAKE.wait(IDLE_SECONDS)
        WAKE.clear()
        try:
            _drain()
        except Exception:
            log.exception("Autofill loop error")
            time.sleep(5)
```

### WR-05: A required CV file input that is hidden is neither filled nor reported, so the job can go `ready` without a CV

**File:** `api/autofill.js:29-31`
**Issue:** `eligible()` requires `el.getClientRects().length > 0`. Many ATS forms hide the real `<input type=file>` behind a styled button or drop zone. That input is then never scanned. The CV is not uploaded, D-17 never triggers, and a required CV is not counted among unfilled required fields. Playwright's `set_input_files` works on hidden inputs. The ponytail notes cover label and required heuristics but not this case.
**Fix:** In `eligible`, allow `type=file` inputs without the visibility check (keep the disabled and readOnly checks). Or at least add a `ponytail:` note naming the ceiling.

### WR-06: Profile fill uses substring label matching, so the applicant's own details land in other people's fields silently

**File:** `api/autofill.py:652-665`
**Issue:** `"email" in label` and `any(w in label for w in ("phone","mobile","telephone"))` match "Referee email", "Manager's phone", "Emergency contact phone" and similar. These are exact-style profile fills (`color` None), so there is no outline or amber warning. `required` is satisfied and the job goes `ready` with another person's details field holding the applicant's own data.
**Fix:** Skip a label that contains referee, reference, manager, supervisor, emergency, employer, recruiter or friend before applying the substring rules. Alternatively, restrict substring matching to the `autocomplete` and `type` hints, and use the label only for exact short labels such as "email" or "email address".

## Info

### IN-01: Live tests pass vacuously when no browser is installed

**File:** `api/test_autofill.py:1406-1408`
**Issue:** Tests such as `test_false_submit_detection` begin with `if not live(): return`. On a machine without Edge or Chrome (CI), they report green with no assertions. This is the only coverage for the never-submit guarantee.
**Fix:** Use `pytest.skip` (or print SKIPPED) instead of a silent `return`.

### IN-02: `_cooling()` mutates `COOLDOWN` from two threads on the tick-timeout path

**File:** `api/autofill.py:154-159, 689-693`
**Issue:** Normally `_busy()` (autofill thread) and `tick` (browser thread) never overlap, because `_drain` waits on the result. After `TICK_TIMEOUT_SECONDS` the tick keeps running while the autofill thread calls `_busy()` again. That can raise `RuntimeError: dictionary changed size during iteration` or `KeyError` on `del`.
**Fix:** Use `COOLDOWN.pop(job_id, None)` and iterate over `list(COOLDOWN.items())`. Better, only let the browser thread touch `COOLDOWN`.

### IN-03: `_open_slot` can adopt an unrelated blank tab

**File:** `api/autofill.py:230`
**Issue:** The reuse test is `p.url == "about:blank" and p not in PAGES`. It can take a popup that is still `about:blank` while loading, or a blank tab the person opened. The Apply popup then fails `_adopt`'s opener check against the wrong page.
**Fix:** Reuse only the page the context opened at launch (remember it in `_open_context`), or drop the reuse and always call `ctx.new_page()`.

### IN-04: The no-form clock is not restarted after an Apply click or a popup adoption

**File:** `api/autofill.py:275, 305, 479-490`
**Issue:** `slot.started` is only reset when a password page is left. After Apply, or after `_adopt`, an already-old `started` makes `_step` write `needs_input` "Couldn't find the application form" at once. `_fill_pass` overwrites it in the same step if the form is found. If the form loads slowly, the person sees that reason, and the in-tab bar shows it, even though the D-09 30 s window was meant to restart for the new page.
**Fix:** Set `slot.started = time.monotonic()` where `apply_sig` and `apply_at` are set, and in `_adopt`.

---

_Reviewed: 2026-11-21_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
