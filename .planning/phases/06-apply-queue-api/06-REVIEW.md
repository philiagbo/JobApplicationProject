---
phase: 06-apply-queue-api
reviewed: 2026-11-22T00:00:00Z
depth: standard
files_reviewed: 10
files_reviewed_list:
  - api/app.py
  - api/autofill.py
  - api/db.py
  - ui/src/App.tsx
  - ui/src/components/QuestionsBox.tsx
  - ui/src/components/QueueRow.tsx
  - ui/src/index.css
  - ui/src/lib/queue.ts
  - ui/src/pages/Queue.tsx
  - ui/src/useJobActions.ts
findings:
  critical: 0
  warning: 3
  info: 4
  total: 7
status: issues_found
gap_review_06_06:
  reviewed: 2026-12-04
  files:
    - api/autofill.py
    - api/test_autofill.py
  critical: 1
  warning: 3
  info: 2
  total: 6
---

# Phase 6: Code Review Report

**Reviewed:** 2026-11-22
**Depth:** standard (diff 778ffcf..HEAD)
**Files Reviewed:** 10
**Status:** issues_found

## Summary

Phase 6 replaces the auto-claim worker with an explicit open-request model (REQUESTS deque, `request_open`, `open_job`), adds the `/api/queue`, `/api/jobs/<id>/open`, `/api/questions` routes, the `unanswered_jobs` link table, and the Queue page with its Questions box.

The core flows trace correctly:
- The status transitions are guarded in SQL.
- `local_only` still covers the new routes, so cross-site POSTs are blocked.
- Nothing calls Playwright from a Flask thread. `open_job` goes through `browser.submit`, and `replan` writes plain attributes only.
- The cap and sign-in pause behave as designed.
- `usePoll` aborts the older in-flight request when `refresh()` runs, so the stale-poll flicker I suspected does not occur.
- The leftover `claim_next`, `next_queued_id` and `COOLDOWN` code is fully removed, and no non-test caller remains.

Verification: `api/test_autofill.py` (70 tests) and `api/test_api.py` (71 tests) pass when run alone. `tsc -b` is clean, and oxlint reports only a pre-existing App.tsx warning. A full `pytest api` run showed 106 failures and 41 errors (the `test_ui_smoke` ones are among them). I did not diagnose them. They look like cross-file or environment effects, since `test_api.py` passes alone. They are worth a separate look.

No security or data-loss blockers. The findings below are robustness and quality issues.

## Warnings

### WR-01: Saving a Questions-box answer silently overwrites an existing saved answer for the same question

**File:** `api/db.py:433-449` (via `api/app.py:263-269`, `api/db.py:487-504`)
**Issue:** `list_unanswered` lists a question when a saved answer exists but does not map onto *that job's* options (`find_answer(..., opts) is None`). Saving through `/api/questions` goes to `save_answer`, which upserts on `question` and replaces `answers.answer`. Example:
- The person has "Are you authorised to work in the UK?" saved as "Yes".
- A form offers radios "Authorised" and "Not authorised", so the question is listed with those options.
- Answering "Authorised" overwrites "Yes" for every other form, with no warning.

The unanswered-questions box is described as "had no saved answer", but here it edits an existing one. Last write wins across jobs with different option wordings, so answers can flip back and forth, and the next fill pass in the other tabs uses whichever was saved last.
**Fix:** When `/api/questions` is called for a question that already has an answer, do not overwrite it. Either:
- store the option text as a separate answer keyed by question plus options (a bigger change); or
- return 409 and let the person edit it on the Profile page; or
- as the minimal fix, tell the person in the UI that the saved answer will be replaced when `list_unanswered` already knows the question has an answer (return a flag such as `has_answer: true` per item and render a hint).

### WR-02: A request taken from `REQUESTS` is lost whenever the tick returns or raises after `_take_requests()`

**File:** `api/autofill.py:123-143`
**Issue:** `wanted = _take_requests()` empties the deque, but the tick can still leave before `_open_wanted(conn, wanted)` runs, and the requested jobs are then dropped silently.
- `_lost_context(conn)` at line 140 returns True: the person closed the window during this tick's pump, and a job queued a moment before is dropped.
- `_reap` or `_flush` raises.
- `_open_context` raises `BrowserUnavailable` (documented in the ponytail comment).

In each case the job stays Waiting with no tab, and `_busy()` no longer sees any request. That is consistent with D-02 only for the BrowserUnavailable case. The lost-context case contradicts the intent that a queue action opens its tab on the next tick.
**Fix:** Take the requests as late as possible, or put them back on early exit:
```python
wanted = _take_requests()
try:
    ...
    if _lost_context(conn):
        REQUESTS.extendleft(reversed(wanted))  # or deliberately drop; document which
        return
finally:
    ...
```
At the least, put them back on the `_lost_context` return and on an unexpected exception. Keep the documented drop for `BrowserUnavailable`.

### WR-03: `Skip job` closes the job's open tab without confirmation, losing unsaved typed input

**File:** `ui/src/components/QueueRow.tsx:91`, `api/autofill.py:223-224`
**Issue:** `skip` is one click with no confirmation, whereas "Mark as applied" has a confirm step. Server side, `_reap` calls `_close(slot)` for a skipped job, which closes the browser tab. Anything the person typed into that application form (long free-text answers, uploaded files) is gone. `_close` does not run `_capture`. The Undo toast only restores the row as Waiting, with the tab "stays closed" (D-16), so the work is not recoverable. The Skip button sits right next to Continue applying.
**Fix:** Either confirm Skip when `job.open` is true (reuse the `confirm` state in `QueueRow`), or have `_reap` capture answers from the page before closing, as the submit path does. If D-16 deliberately accepts this, add a note in the confirm or hint text: "Skipping closes its tab."

## Info

### IN-01: `_open_job` return value is never used

**File:** `api/autofill.py:258, 266-296, 302`
**Issue:** `_open_job` returns True or False on every path, but both callers (`_open_wanted`, `open_job`) discard it. `app.job_open` re-reads the row through `list_queue` instead. This is dead code that suggests a contract nobody honours.
**Fix:** Drop the return values, or have `open_job` return them and use them in the route to separate "left the queue" (404 or 409) from "could not open" (502).

### IN-02: `notify()` reuses `failed: true` to mean "no Undo button"

**File:** `ui/src/useJobActions.ts:56-57`
**Issue:** `notify("Saved your answer...")` is a success message but is stored with `failed: true`. Any future styling or announcement keyed on `failed` (red toast, error role) would misreport a success.
**Fix:** Add a `plain?: boolean` field to `Toast` and hide Undo on `failed || plain`.

### IN-03: Option strings are used as React keys and radio values without de-duplication

**File:** `ui/src/components/QuestionsBox.tsx:72, 86`, `api/db.py:473-476`
**Issue:** `record_unanswered` validates option count and length but not uniqueness. A form that repeats a label (for example two "Other" radios) produces duplicate `key={o}` values, a React warning and unstable rendering, and a radio group where both look checked.
**Fix:** De-duplicate in `record_unanswered` while preserving order: `options = list(dict.fromkeys(options))` before validation.

### IN-04: A failing `/api/questions` poll is invisible when no data has loaded yet

**File:** `ui/src/pages/Queue.tsx:93, 112`
**Issue:** The "Could not refresh" banner shows only when `questions.data && questions.error`. If the first questions poll fails, the box is simply absent. Worse, the empty-state panel ("Your Apply queue is empty") can show with no hint that the questions endpoint is down, and `!questions.data?.length` treats an error like zero questions.
**Fix:** Gate the empty state on `questions.data` having loaded (`questions.data && !questions.data.length`) or show the same status line when `questions.error` is set without data.

---

_Reviewed: 2026-11-22_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_


## Gap closure 06-06 review (2026-12-04)

**Scope:** `git diff fa2f596 e3096e8 -- api/autofill.py api/test_autofill.py` (plan 06-06, G-06-4: the `_adopt` gate, the `clicked_apply` reset, fixtures and `test_popup_after_board_fallback`). **Depth:** standard. **Status:** issues_found.

**Summary.** The change does what the plan says and the cross-checks I ran hold:
- No path can click Submit. The only added click opportunity is the existing `_pick_apply` Apply click, now allowed once per board hand-over. Each hand-over needs a person-opened popup from the board tab, which is never scanned or clicked, so the reset cannot loop by itself.
- The opener check (`p.opener() == slot.page`) is intact in both branches, and `p in PAGES` still stops a tab being adopted by two slots.
- Adoption cannot cycle. `_adopt` only looks at tabs whose opener is the slot's current page, and the old page is closed or left untracked, so each hand-over moves strictly to a new tab.
- Threading is unchanged: `_adopt` runs on the browser thread from `_step` and `_fill_pass`, and `NEW_PAGES` is only touched there. No Python 3.9 issues (no new syntax, no new typing constructs).
- I ran `test_popup_after_board_fallback`, `test_apply_popup`, `test_board_popup_adopted` and `test_board_popup_falls_back` three times against a live browser. All passed each time (about 22 s).

The problems are in what the widened gate adopts, and in what the new test does not pin down.

## Critical Issues

### CR-01: A popup from a no-form, no-password page now closes that page, which breaks SSO/OAuth sign-in and can strand a non-board job with no tab

**File:** `api/autofill.py:387-392, 417-420` (with `api/autofill.py:201-215`)
**Issue:** For a non-board slot, `_adopt` used to run only inside 30 s of the app's own Apply click. It now runs on every step once the page has been scanned and shows no form and no password. The check is `slot.has_form or slot.pw`, and a page with only an email field, or with only "Sign in with Google/Microsoft/LinkedIn" buttons, passes it. The first such popup that is an http, non-board URL and has this page as opener is adopted, and `old.close()` closes the page that opened it.

OAuth popups rely on their opener (`window.opener` messaging, or the opener staying alive to receive the token). Closing the opener mid-flow stops the sign-in from completing. The popup then closes itself, and `_reap` sees `slot.page.is_closed()`:
- If `board_page` is set (the job came from a board), the slot falls back to the board tab with `REASON_BOARD`.
- If `board_page` is None (a job whose URL is the employer page itself, or any slot whose board fallback was already used), it goes to `_requeue`. The job returns to Waiting with no tab at all.

The ponytail comment says "Nothing typed is lost; the board tab fall-back or Continue applying gets it back". That holds only for board-origin jobs, and it ignores that the sign-in itself fails. `test_popup_after_board_fallback` covers only a login page that has a password field (`/signin_sso`, so `pw` is True). That is the case the existing guard already handled. The SSO-only case the comment admits to is not tested.
**Fix:** Do not close the opener on the person path. Keep the old page open and untracked, and remember it, as the board branch already does:
```python
if board or not app_click:
    slot.board_page = slot.board_page or old   # old stays open; _reap can fall back to it
    ...
    return                                      # skip old.close() unless app_click (D-06)
```
`_reap`'s fallback currently sets `slot.board = True` and `REASON_BOARD`. Generalise it (for example, a separate `slot.parent_page` that returns the slot to the opener with `REASON_NO_FORM` and no board flag). If that is too big for this gap, at least restrict the person path to popups from pages whose URL is not an obvious auth step, or leave the old page open and only close it after the new tab has shown a form.

## Warnings

### WR-01: The person path adopts popups the page opened on its own, and `has_form == False` is not proof that nothing is typed, so adoption can still close a working tab

**File:** `api/autofill.py:387-395, 417-420`
**Issue:** The scan gate (`slot.sig is None`) only says the page was scanned once. It does not say the person clicked anything:
- `since = slot.started` is the time the job's tab opened (not reset on non-board adoption). A page that opens its own popup within 30 s of loading (chat, survey, "download our app", cookie partner window) is adopted on the second step, because it is an http URL with this page as opener, and the job's real page is closed.
- `has_form` comes from the last `_fill_pass`. A single-page app that renders its form after the first scan, or a form made of controls the scanner does not count (custom widgets, shadow DOM, a cross-origin iframe where `frame.evaluate` raises `Error` and is skipped at `_fill_pass`), reports `has_form == False` while the person is typing. A "Terms" link with `target=_blank` then moves the job and closes that page, and anything typed is lost. The SuccessFactors debug note names custom widgets as an open blind spot.

The ponytail comment claims "Nothing typed is lost". That is not established by the code.
**Fix:** Same direction as CR-01: do not close the old page unless the app clicked Apply. For the person path, leave the opener open (untracked) and fall back to it from `_reap`. If closing stays, also require that the page has no non-empty countable input, using the signature's `empties` against a count of fields. A smaller step is to ignore popups opened before the first scan, using a `slot.scanned_at` timestamp and `t >= scanned_at`. That also removes the "popup older than the page's current state" cases.

### WR-02: Test never exercises the opener check or the has_form guard, though the plan marks both prohibitions as verified by test

**File:** `api/test_autofill.py:2147-2190`
**Issue:** The plan's prohibition "MUST NOT adopt a tab that the job's current tab did not open" and truth "popups from a page with a form are not adopted" are marked `verification: test`. The new test checks:
- the blank popup (`about:blank`, filtered by `http_url`, not by the opener),
- the unscanned wait (`replan`),
- a password page.

Nothing checks:
- a tab opened by a different page, for example a Ctrl+T tab or another job's popup, while the slot's page is scanned and has no form; deleting `p.opener() == slot.page` would still pass;
- a page with a form (`has_form` True) opening a popup, the main guard that keeps a filled form alive.

This is the only protection for the "could a form tab lose its job" requirement.
**Fix:** Add two short assertions to the same test:
```python
other = browser.submit(lambda pw: autofill.ctx.new_page()).result(30)   # not opened from d
browser.submit(lambda pw: other.goto(BASE + "/form_b")).result(30)
n_ticks(3)
assert autofill.slots[j].page is not other and other not in autofill.PAGES
# and: on the /form_b slot e (has_form True) open a link with target=_blank and assert slot.page stays e
```
Add an SSO-only fixture (no password field, no form) once CR-01 is decided.

### WR-03: The negative checks in the new test are weak and the cleanup is not failure-safe

**File:** `api/test_autofill.py:2181-2188`
**Issue:** `assert browser.submit(lambda pw: sso.input_value("#fn")).result(30) == ""` passes whenever the page is unfilled for any reason, and `sso` is a `/form_b` tab that may not be tagged yet. The real assertions are `sso not in autofill.PAGES` and `url_path(s) == "/signin_sso"`, so the `input_value` line adds nothing and can fail with a Playwright timeout on a slow load instead of a clear assertion. The final `sso.close()` and `board_page.close()` run only if every earlier assert passes, so a failure leaves tabs open in the shared context for later tests (`fresh()` closes only the tabs in `PAGES`, not untracked ones like `board_page` or `sso`). The timing windows are also fixed: `n_ticks(3)` and `n_ticks(1)` rely on the 30 s `NEW_PAGES` window and on one tick being enough, which holds today but not under a slow machine.
**Fix:** Drop the `input_value` assertion and assert `sso not in autofill.PAGES` and `COUNTS["POST /post"] == 0` only. Wrap the body in `try/finally` that closes the opened pages.

## Info

### IN-01: `slot.started`, `has_form` and `pw` are not reset on board hand-over or fallback, so the first step after a hand-over gates on stale values

**File:** `api/autofill.py:409-413, 387, 206-213`
**Issue:** The board branch resets `started` and `clicked_apply` but not `has_form` or `pw`, and `_reap`'s fallback to the board tab resets neither `started` nor the flags. After a previous form tab (`has_form` True) falls back to the board and the person opens a new employer popup, the first `_adopt` on the new tab returns early on the stale `has_form`. The flags are refreshed by the first `_fill_pass` in the same step, so the effect is one step of delay, and app-click adoption is not affected because the click sets `has_form = False`. It does mean `_adopt`'s gate is order-dependent.
**Fix:** In the board branch also set `slot.has_form = slot.pw = False`.

### IN-02: Reused `NEW_PAGES` entries for an old untracked popup can be adopted by the board slot after a fallback

**File:** `api/autofill.py:393-398`
**Issue:** On fallback to the board tab, `slot.started` still holds the original open time, so a still-open, untracked popup the person opened from the board within the last 30 s, but which the slot did not pick, qualifies as `t >= since` and is adopted immediately on the next step. Pre-existing for the board branch, but the reset of `clicked_apply` now makes the adopted tab receive an Apply click.
**Fix:** Set `slot.started = time.monotonic()` in `_reap`'s fallback branch.

---

_Gap review: 06-06 (G-06-4), 2026-12-04_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
