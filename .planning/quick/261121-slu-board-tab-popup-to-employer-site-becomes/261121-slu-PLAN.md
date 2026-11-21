---
phase: quick-261121-slu
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - api/autofill.py
  - api/test_autofill.py
autonomous: true
requirements: [FILL-01, FILL-02, FILL-06]

estimate:
  tokens: 50000
  raw_tokens: 50000
  tasks: 2
  confidence: low

must_haves:
  truths:
    - "When the person opens a new tab from a job-board tab (core.is_board) and that tab reaches an http(s) page whose host is not a board host, the new tab becomes the job's tab: the normal fill loop fills it, the in-tab bar shows there, `state` reports board False, and the job ends ready or needs_input from the form (D-06 adapted, D-18)"
    - "The board tab is not closed: it leaves PAGES, so its bar removes itself and closing it later is not treated as the job's tab closing"
    - "A new tab that is still about:blank (or any non-http(s) URL), is on a board host, was not opened by the slot's page (a stranger tab, another slot's tab) or is already in PAGES is never adopted; the job stays needs_input 'Job board: copy answers from the panel'"
    - "If the adopted tab closes before Submit while the board tab is still open, the slot goes back to the board tab: board True, needs_input 'Job board: copy answers from the panel', not requeued, no cooldown. With the board tab gone too, the job requeues as before (D-03)"
    - "No page on a board host is ever scanned, filled or clicked, even in a slot that left its board (D-18)"
    - "All Playwright work stays on the browser thread inside tick/_step; the context 'page' handler still only appends to NEW_PAGES (Pitfall 1)"
    - "test_autofill passes with 59 tests (57 at HEAD plus 2 new); nothing is staged or committed; the user's server on 8765, its window and api/data are untouched"
  artifacts:
    - path: "api/autofill.py"
      provides: "_adopt board branch, Slot.board_page, the _reap fall-back to the board tab, the board-host guard in _step"
    - path: "api/test_autofill.py"
      provides: "/board_popup fixture, open_popup helper, test_board_popup_adopted, test_board_popup_falls_back"
  key_links:
    - from: "_step"
      to: "_adopt"
      via: "called before the board early return, so board slots look for the person's popup every tick"
      pattern: "_adopt\\(slot\\)"
    - from: "ctx.on('page') handler"
      to: "NEW_PAGES -> _adopt"
      via: "handler only records (page, monotonic time); _adopt reads p.url and p.opener() on the tick"
      pattern: "NEW_PAGES"
    - from: "_reap"
      to: "Slot.board_page"
      via: "closed adopted tab with the board tab still open: slot points back to it and _set(REASON_BOARD)"
      pattern: "board_page"
---

<objective>
Make a job-board tab hand over to the employer's site. When the person clicks the board's own Apply and the board opens the employer's page in a new tab, that tab becomes the job's tab: normal autofill and the in-tab bar run there. Today the new tab gets nothing, because `_step` returns at once for `slot.board`, so `_adopt` never runs for board slots. `_adopt` also only adopts after the app's own Apply click (`slot.apply_at`), and on a board the app never clicks.

Purpose: board jobs (LinkedIn, Indeed, Reed, CV-Library, Totaljobs) are filled whenever the real form is on an employer or ATS site. The board pages themselves are still never operated (D-18, D-19).

Planner decisions (each is reversible, a few lines):
- Kept out: switching a board slot when its own tab navigates off the board in the same tab. The boards' external Apply opens a new tab. A same-tab rule cannot tell an employer site from a sign-in page (accounts.google.com) or anything else the person browses to. It would also flip at once for board-source jobs whose link is not on a board host (tracking links, and every board fixture here).
- Added: falling back to the board tab when the adopted tab closes (Task 2). The opener rule also adopts tabs that are not the employer's form. Examples: LinkedIn or Indeed "Continue with Google" sign-in popups, which close themselves, and a company link the person closes. Without the fall-back, the job would requeue with a 10-minute cooldown while the board tab sat open with no bar.
- Added: the one-line board-host guard in `_step` (Task 2). Once `slot.board` is False, nothing else stops the fill loop from running on a board page the adopted tab later reaches (for example an employer's "Apply with LinkedIn" redirect).
- Unchanged: NO_FORM_SECONDS as the NEW_PAGES window. An entry's time is the popup's own creation time, not the slot's start, so the person can read the board page for as long as they like. 30 s only has to cover the popup's about:blank, then board redirect, then employer hops, which take a few seconds.

Rules for the executor:
- Do NOT stage or commit anything. The user approves every commit.
- Do not stop the user's Job Helper server on port 8765. Do not touch api/data or api/data/browser-profile. Do not kill browsers by name. The tests use a temp DB and profile and quit only their own browser over CDP.

Output: the two changed files. All test_autofill tests green.
</objective>

<execution_context>
@~/.claude/gsd-core/workflows/execute-plan.md
@~/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.claude/CLAUDE.md
@.planning/phases/05-autofill-worker/05-CONTEXT.md
@api/autofill.py
@api/core.py

Code facts the tasks rely on (read at HEAD b3dde93):
- api/autofill.py: `Slot.__init__` (`started`, `board`, `apply_at`, `apply_sig`, `sig`, `empties`, `url`, `next_sig_at`, `cleared`, `filled`); `NEW_PAGES` filled only by `ctx.on("page", ...)` in `_open_context` and pruned at the end of `tick` (older than NO_FORM_SECONDS, or closed); `_reap` first loop: a closed `slot.page` means `_drop` if done, else `_requeue` (D-03); `_step` first line returns for done, board or submitted, then calls `_adopt(slot)`; `_adopt` returns unless `apply_at` is set, then adopts the first NEW_PAGES page with `t >= apply_at`, not in PAGES, not closed, `p.opener() == slot.page`, resets slot memory and closes the old tab; `_on_call` "state" returns `{"title","status","reason","board"}` and None for pages not in PAGES (the bar then removes itself, autofill.js poll every 2 s); `_set(conn, slot, to, reason)` closes the slot when the row changed elsewhere; `db.fill_set` accepts queued, ready, needs_input, applied only (no way back to filling, so the board reason stays in the DB until the first fill pass or the 30 s no-form reason replaces it, which is acceptable).
- api/core.py: `is_board(url, source="")` reads the module global `BOARD_DOMAINS` at call time (exact host or subdomain); `http_url(url)` is True only for http(s) with a host, and rejects localhost and LAN hosts unless `ALLOW_PRIVATE_HOSTS` (tests set it True).
- api/test_autofill.py: fixture server on 127.0.0.1 (`BASE`, `serve`, `_server.server_address[1]`; localhost reaches the same server, as `/rules` shows), `seed_applicant()` makes `/form_b` end ready, board fixtures use `source="linkedin"`/`"indeed"`/`"reed"` on 127.0.0.1 links, helpers `fresh`, `live`, `add_job`, `queue`, `ticks`, `n_ticks`, `statuses`, `get`, `on_page`, `url_path`, `bars`, `no_bar_for`, `patched`; `test_bar_live` shows the stranger-tab pattern (`autofill.ctx.new_page()` then goto); `reset_autofill` closes only tracked tabs, so a test must close any untracked tab it opens.
- Baselines at HEAD: `cd api && ../.venv/bin/python -m pytest test_autofill.py -q` gives 57 passed in 78 s. None of the three positive gate literals in the verification section exists yet. Nothing is staged. Running `-k test_apply_popup` alone fails at HEAD (it counts pages and reuses the first blank tab); use the full suite as the gate, and `-k board_popup` only for the new tests.
</context>

<tasks>

<task type="tracer">
  <name>Task 1: End-to-end "board tab, person's popup to the employer form, filled": adopt it in _adopt</name>
  <files>api/autofill.py, api/test_autofill.py</files>
  <action>
In api/autofill.py (Python 3.9 and 3.12, ponytail shortest diff, comments short):
1. `_adopt(slot)`: add the job-board case (D-06 adapted for boards, D-18). When `slot.board` is True, the lower time bound is `slot.started` instead of `slot.apply_at`, and the apply_at / has_form / NO_FORM_SECONDS guard at the top does not apply. For non-board slots, keep that guard and the `slot.apply_at` bound exactly as today. In the NEW_PAGES loop, keep the existing skips: opened before the bound, already in PAGES, closed. For a board slot only, also skip any page whose `p.url` fails `core.http_url` or passes `core.is_board`: still about:blank, a chrome-error page, a localhost or LAN page, or another board host. Do this check before `p.opener()` so no round trip is spent. The page stays in NEW_PAGES and is looked at again on the next tick. Keep the `p.opener() == slot.page` test unchanged; it is what excludes stranger tabs and other slots' tabs. On a match, run the same swap and resets as today: PAGES pop old, `slot.page = p`, `PAGES[p] = slot`, sig/empties/apply_sig/apply_at/url set to None, next_sig_at 0.0, cleared and filled emptied. Then, for a board slot only: set `slot.board = False`, restart the no-form clock with `slot.started = time.monotonic()`, and return WITHOUT closing the old tab. The person opened the board tab and may still want it; leaving PAGES is enough. For a non-board slot, keep closing the listing tab as today (D-06). Rewrite the docstring in one or two lines to cover both cases. Update the NEW_PAGES comment so it says the tick adopts both the Apply popup and a board tab's popup.
2. `_step`: the first line currently returns for `slot.board` together with done and submitted. That is the root cause. Make it return only for `slot.done` or `slot.submitted is not None`. Next, call `_adopt(slot)`. Then return if `slot.board` is still True, with a short comment that a job-board page is never scanned, filled or clicked (D-18, D-19). Non-board slots behave exactly as before, since they already called `_adopt` at this point.
3. Pitfall 1: the new Playwright touches (`p.url`, `p.opener()`, `p.is_closed()`) all live in `_adopt`, which runs from `_step` on the tick. Do not touch the `ctx.on("page")` handler. Do not change NO_FORM_SECONDS (see the objective).

In api/test_autofill.py:
4. Fixture next to `/board`: `serve("/board_popup", ...)`, a board stand-in page with an h1 and three controls:
   - `<a id="employer" href="/form_b" target="_blank">Apply on company site</a>`
   - `<a id="other_board" href="http://localhost:%d/form_b" target="_blank">See similar jobs</a>`, formatted with `_server.server_address[1]`
   - `<button id="blank" onclick="window.open('about:blank')">Share</button>`
   None of these texts is a final-submit wording, so the click reports never mark the job applied.
5. Helper `open_popup(job_id, selector)` next to `bars()`. It plays the person clicking a link on the job's tab. Through `browser.submit` it takes `page = autofill.slots[job_id].page`, runs `page.click(selector)` inside `page.expect_popup()`, and returns `info.value`.
6. `test_board_popup_adopted`, placed after `test_board_tab_close_requeues` and before DEMO_STEPS:
   - Start with `fresh()`; return if `not live()`; then `seed_applicant()`.
   - Inside `patched(core, "BOARD_DOMAINS", core.BOARD_DOMAINS + ("localhost",))`, with a comment that localhost stands in for a second board host:
     - Add the job with `add_job("/board_popup", source="linkedin")`, queue it, and tick until needs_input. Keep `board_page = autofill.slots[j].page`.
     - Open `other = open_popup(j, "#other_board")` and `blank = open_popup(j, "#blank")`. Open a stranger tab (`autofill.ctx.new_page()` then goto `BASE + "/form_b"` on the browser thread, as test_bar_live does).
     - Run `n_ticks(5)`. Assert: the slot's page is still `board_page`; `slot.board` is True; status is needs_input; fill_reason is `autofill.REASON_BOARD`; none of the three tabs is in `autofill.PAGES`.
     - Close all three on the browser thread while still inside the patch, so the localhost tab can never be adopted once the patch ends.
     - Open `popup = open_popup(j, "#employer")` and tick until status is ready.
   - After the patch, assert:
     - `autofill.slots[j].page is popup` and `url_path(j) == "/form_b"`
     - `on_page(j, lambda p: p.input_value("#fn")) == "Ada Lovelace"`
     - `autofill._on_call({"page": popup}, "state")["board"] is False`
     - `board_page not in autofill.PAGES`, and `browser.submit(lambda pw: board_page.is_closed()).result(30) is False`
     - `ticks(lambda: bars(popup) == 1, 5)`, then `no_bar_for(board_page)`
     - `COUNTS["POST /post"] == 0`
   - Finally close `board_page` on the browser thread; it is untracked, so `reset_autofill` would not.
  </action>
  <verify>
    <automated>cd api && ../.venv/bin/python -m pytest test_autofill.py -q -k board_popup && grep -c "def test_board_popup_adopted" test_autofill.py</automated>
  </verify>
  <done>test_board_popup_adopted passes. The employer popup is the job's tab, filled and ready, and `state` reports board False. The board tab is open and untracked with no bar. The about:blank, board-host and stranger tabs were not adopted. The grep prints 1. Nothing staged.</done>
</task>

<task type="auto">
  <name>Task 2: Adopted tab closes: back to the board tab; a board host is never operated</name>
  <files>api/autofill.py, api/test_autofill.py</files>
  <reversibility rating="reversible">A few lines in _reap and _step; deleting them restores the plain D-03 requeue.</reversibility>
  <action>
In api/autofill.py:
1. `Slot.__init__`: add `self.board_page = None`, commented as: the job-board tab this slot's tab was adopted from; the slot goes back to it if the adopted tab closes before Submit.
2. `_adopt` board branch (Task 1): also set `slot.board_page = old`.
3. `_reap`, first loop (a closed `slot.page`): if `slot.done`, `_drop` as today. Otherwise, check whether `slot.board_page` is set, still open (`not slot.board_page.is_closed()`) and not in PAGES (a blank untracked tab can be claimed by another job). If so, go back to it:
   - PAGES pop the closed page
   - set `slot.page` to the board page, `slot.board = True`, `slot.board_page = None`
   - `PAGES[slot.page] = slot`
   - `_set(conn, slot, "needs_input", REASON_BOARD)` (D-19; `_set` already closes the slot if the row changed elsewhere)
   In every other case, `_requeue` exactly as today (D-03). Add a one-line comment saying why: a tab adopted from a board may be a sign-in popup or a page the person closes, and the board tab is still the job's tab.
4. `_step`: after the no-form check and before `_signature`, return when `core.is_board(slot.page.url)`, with a comment citing D-18. A slot that left its board, or any job whose tab reaches a board host, never scans, fills or clicks there, and filling resumes once the tab is back on a non-board page. Putting it after the no-form check means a non-board job redirected to a board gets "Couldn't find the application form" after 30 s instead of sitting in filling. `page.url` is a local Playwright property with no round trip. For the board-source fixtures on 127.0.0.1 it never triggers, because they return earlier on `slot.board`.

In api/test_autofill.py:
5. `test_board_popup_falls_back`, right after test_board_popup_adopted:
   - Start with `fresh()`; return if `not live()`; then `seed_applicant()`.
   - Add the job with `add_job("/board_popup", source="indeed")`, queue it, and tick until needs_input. Keep `board_page`.
   - Run `popup = open_popup(j, "#employer")`, tick until ready, and assert `autofill.slots[j].board_page is board_page`.
   - Inside `patched(core, "BOARD_DOMAINS", core.BOARD_DOMAINS + ("localhost",))`:
     - Navigate the job's tab with `on_page(j, lambda p: p.goto("http://localhost:%d/simple" % _server.server_address[1]))` (the employer's tab moving on to a board page). Run `n_ticks(5)`.
     - Assert `on_page(j, lambda p: p.input_value("#fn")) == ""`, and that the `[data-jh]` count on the page is 0: never scanned or filled on a board host. Without the guard, /simple fills within a tick or two.
     - Close the job's tab with `on_page(j, lambda p: p.close())`.
     - Tick until `j in autofill.slots and autofill.slots[j].page is board_page`.
   - Assert `autofill.slots[j].board` is True, status is needs_input, fill_reason is `autofill.REASON_BOARD`, and `j not in autofill._cooling()`.
   - Run `ticks(lambda: bars(board_page) == 1, 5)`.
   - Close the board tab with `on_page(j, lambda p: p.close())`, tick until queued, and assert `j in autofill._cooling()` (D-03 unchanged).
6. Run the full test_autofill suite. Do not run anything that uses port 8765 (no `--demo`).
  </action>
  <verify>
    <automated>cd api && ../.venv/bin/python -m pytest test_autofill.py -q && grep -c "board_page" autofill.py && grep -c "is_board(slot.page.url)" autofill.py && git diff --cached --quiet && echo nothing-staged</automated>
    <human-check>Not run by the executor: the user's own window. After a restart of Job Helper, queue a LinkedIn or Indeed job whose Apply goes to the company site. Click the board's Apply: the employer tab gets the bar and filled fields, and the board tab stays open with no bar. Close the employer tab: the board tab gets its bar and panel back.</human-check>
  </verify>
  <done>59 passed (57 plus 2). The `board_page` grep is 3 or more. The `is_board(slot.page.url)` grep is 1. "nothing-staged" is printed. `git status` shows only api/autofill.py and api/test_autofill.py changed on top of the files modified before this task.</done>
</task>

</tasks>

<threat_model>
Threat IDs continue the quick-task series (T-psv, T-qy7); this plan uses T-slu.

## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| board page to new tab | An untrusted board page (and anything in its listing) decides where a new tab goes; adoption now lets the fill loop run in that tab |
| page to binding | Unchanged: pages report through the one binding; `_on_call` stays memory and sqlite only |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-slu-01 | Information disclosure | `_adopt` board branch | medium | mitigate | Adopted only when the person opened the tab from the job's own board tab (`p.opener() == slot.page`, opened after the slot started), and the URL passes `core.http_url` (public http(s) only: no localhost, LAN, file or chrome pages) and is not a board host. The app never clicks Submit. Remaining risk: a page reached from a board link sees the same profile fill as any employer page today. Accepted, because the person chose to click it and reviews before Submit. |
| T-slu-02 | Tampering | `_step` on a board host (site terms, D-18) | high | mitigate | `core.is_board(slot.page.url)` returns before any scan, fill or click, for every slot, including one that left its board. test_board_popup_falls_back asserts /simple on a stand-in board host stays empty and untagged. |
| T-slu-03 | Spoofing | wrong tab adopted into a job | medium | mitigate | Skips: pages in PAGES (other slots' tabs), closed pages, pages opened before the slot started, pages whose opener is not the slot's page. test_board_popup_adopted asserts a stranger tab, an about:blank popup and a board-host popup are not adopted. |
| T-slu-04 | Denial of service | Playwright called from an event handler (Pitfall 1) | low | mitigate | The `page` handler stays a pure append; `p.url`, `p.opener()`, `is_closed()` run only in `_adopt` and `_reap` on the tick. |
| T-slu-05 | Tampering | never-submit guarantee | high | mitigate | No new click anywhere. The full test_autofill suite (test_never_clicks_submit, test_multipage_never_clicks_next, test_false_submit_detection) must pass. Board-page link texts used in tests are not final-submit wordings. |
| T-slu-06 | Repudiation | job silently requeued or orphaned when the adopted tab closes | low | mitigate | The `_reap` fall-back points the slot back at the open board tab with REASON_BOARD. When the board tab is gone too, D-03 requeue is unchanged. Both are asserted in test_board_popup_falls_back. |
| T-slu-SC | Tampering | npm/pip/cargo installs | high | accept | No package installs; stdlib, Playwright and existing modules only. |
</threat_model>

<verification>
- `cd api && ../.venv/bin/python -m pytest test_autofill.py -q`: 59 passed (baseline 57 passed at HEAD). Two test_core DNS tests fail on this Mac already and are out of scope.
- Positive gates (all absent at HEAD): `grep -c board_page api/autofill.py` is 3 or more; `grep -c "is_board(slot.page.url)" api/autofill.py` is 1; `grep -c "def test_board_popup" api/test_autofill.py` is 2.
- `git diff --cached --quiet` succeeds (nothing staged). Nothing committed. Port 8765, the user's window and api/data were never touched.
</verification>

<success_criteria>
- A board job's employer popup (opened by the person from the board tab, on a non-board http(s) host) becomes the job's tab. It is filled by the normal loop with the bar showing, and `state` board is False. The board tab stays open and untracked.
- Blank, board-host, stranger and other-slot tabs are not adopted.
- Closing the adopted tab with the board tab open returns the slot to the board tab (REASON_BOARD, no requeue). Board-host pages are never operated.
- No new dependency; runs on Python 3.9 and 3.12; all Playwright work stays on the tick.
- No commits and nothing staged.
</success_criteria>

<output>
Create `.planning/quick/261121-slu-board-tab-popup-to-employer-site-becomes/261121-slu-SUMMARY.md` when done. Include:
- the baseline (57 passed) and the final result (59 passed) with the gate outputs
- the planner decisions as built: no same-tab switch, the fall-back to the board tab, the board-host guard, NO_FORM_SECONDS unchanged and why
- the human check result (not run), and the note that the user must restart Job Helper for the change to load
- the statement that nothing was staged or committed
</output>
