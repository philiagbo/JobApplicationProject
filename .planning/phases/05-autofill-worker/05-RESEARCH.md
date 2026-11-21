# Phase 5: Autofill Worker - Research

**Researched:** 2026-11-20
**Domain:** Playwright (sync, Python) form autofill in a visible persistent browser, driven from one thread, inside an existing Flask + sqlite3 app
**Confidence:** HIGH on the thread/event model and Playwright mechanics (all proven by experiment on this machine); MEDIUM on label/required heuristics (they are heuristics; fixtures prove them only on our forms)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** One **visible** (headed) Edge/Chrome window; each application is a tab in it. The existing headless details path (Phase 4 D-14/D-15) stays as it is. Both run on the single Playwright thread.
- **D-02:** Logins persist through a dedicated browser profile folder under `api/data/` (gitignored with the DB), separate from the person's everyday browser so it can run while that browser is open. Reversible: a folder on disk, deleting it only logs the person out.
- **D-03:** If the person closes a job's tab (or the whole window) before Submit, that job goes back to `queued` and refills later. Skipping is the explicit way out (Phase 6).
- **D-04:** Autofill starts on its own: queuing a job is the trigger, and the window opens when the first job starts filling (PLAN.md "starts on its own").
- **D-05:** The job URL is usually a listing. The app clicks an obvious Apply / Apply now link or button (never anything Submit-like), then fills whatever form loads.
- **D-06:** If Apply opens a new tab or popup, that tab becomes the job's tab (same slot) and the listing tab is closed.
- **D-07:** Multi-page forms: the app fills every page that loads in the job's tab. It never clicks Next/Continue itself.
- **D-08:** Login or create-account wall: `needs_input` with reason "Log in to continue"; the tab stays open, and once the form appears the app fills it.
- **D-09:** No Apply button or form found within about 30 s: `needs_input` with "Couldn't find the application form"; tab stays open and the D-07 rule fills it if the person navigates to the form.
- **D-10:** Fields inside same-tab iframes are filled too (Greenhouse-style embeds).
- **D-11:** Only empty fields are filled. Anything already filled (by the site or the person) is left alone.
- **D-12:** Native fields only: text, textarea, select, radio, checkbox, file. Custom JS widgets (React/Workday comboboxes) are outlined red and left for the person - mark with a `ponytail:` comment naming the ceiling and upgrade path.
- **D-13:** Outlines: red = not filled; amber = filled from a fuzzy (not exact) saved-answer match, worth a glance; no outline for exact/profile fills.
- **D-14:** `ready` when every **required** field is filled; unfilled optional fields are outlined red but don't block `ready`. Otherwise `needs_input`.
- **D-15:** Only required unfilled questions are recorded in `unanswered` (times_seen / last_seen), so the Phase 6 list stays short.
- **D-16:** Cover letter goes into cover-letter text areas only. A cover-letter **file** input is outlined red; no file is generated.
- **D-17:** No CV uploaded yet: the CV field is outlined red and blocks `ready` if required, with reason "Upload your CV on the Profile page". Other fields still fill.
- **D-18:** LinkedIn, Indeed, Reed, CV-Library and Totaljobs (the boards' own apply flows) are never filled. The app opens the page and shows the copy-paste panel (D-25). Only company / ATS sites (Greenhouse, Lever, Workday, company pages) are filled. Extends FILL-06 (which names only linkedin.com and indeed.com) to every job board on terms grounds; user-decided.
- **D-19:** A job-board job's status is `needs_input` with reason "Job board: copy answers from the panel". It counts against the tab cap.
- **D-20:** `applied` is set on a final submit: a form submit or a click on a button whose text looks like Submit / Send / Apply, not Next / Continue / Save. Next-style clicks just lead into D-07. The app never clicks Submit (project rule).
- **D-21:** Script-only submits (SPAs) may be missed; accepted, the in-tab bar's "Mark as applied" covers it - `ponytail:` limit.
- **D-22:** On submit, capture what the person typed into red fields plus edits to amber fields, through the existing save-blocking rule (Phase 3 D-12: company name or > 300 chars -> not saved).
- **D-23:** A captured answer that differs from the saved one replaces it (newest wins).
- **D-24:** After submit the tab stays open (the person sees the confirmation), the job is `applied`, its slot frees straight away so the next queued job starts, and the old tab is no longer tracked.
- **D-25:** A small fixed bar is injected into every job tab: job title, status/reason, "Save my answers" (PLAN.md backup) and "Mark as applied". On job-board tabs it expands into the copy-paste panel: profile fields, saved answers and the filled cover letter, each with a Copy button. The bar only reads the page; it never types into or clicks the site's own controls.
- **D-26:** Up to N job tabs at once (default 5, a setting per FILL-04); filled and job-board tabs both count. The next queued job starts as soon as one is applied, closed or skipped.
- **D-27:** On app start, jobs left as `filling` / `ready` / `needs_input` go back to `queued` and refill automatically; `applied` and `skipped` are untouched. Reversible: a start-up UPDATE, no schema change.

### Claude's Discretion
- How the needs_input reason is stored (new column via the guarded `ALTER TABLE` pattern from Phase 4 D-17, or derived) and how it reaches `GET /api/jobs`.
- The cap setting's name and validation range; the Apply-button and submit-button word lists; the "required" detection (attribute, aria-required, asterisk in label).
- How the single Playwright thread interleaves queued tasks with pumping page events for open tabs (the current `_run` blocks on `q.get()`).
- Fixture forms (`api/tests/form_a.html`, `form_b.html` per PLAN.md) and how the end-of-phase human check runs.

### Deferred Ideas (OUT OF SCOPE)
- A Skip button on the in-tab bar - skipping is QUEUE-04 (Phase 6); revisit there.
- Generating cover-letter files for file-upload fields (D-16) and filling custom JS widgets (D-12) - upgrade paths if too many jobs land in needs_input.
- A queue UI page - no roadmap phase covers it yet (Phase 6 is API only); worth adding after Phase 6.
- Out of this phase: the queue listing / unanswered-questions / answer-fills-every-form / skip API (Phase 6, QUEUE-01..04) and any React page for the queue.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| FILL-01 | One dedicated Playwright thread, fed by a `queue.Queue`, runs all browser work | Reuse `browser.submit()`; autofill is a *scheduler thread that submits short `tick(pw)` tasks* to that queue, so `browser._run` stays unchanged (Pattern 1) |
| FILL-02 | Form filled from profile, saved answers and (if field exists) cover letter, tested on local fixtures | Scan JS + pure `plan_field()` + fixtures `form_a.html` / `form_b.html` (Patterns 3-4, Validation) |
| FILL-03 | Each job ends `ready` or `needs_input`, unknown fields outlined | Guarded status write + `fill_reason` column; outline via `el.style` (Patterns 3, 6) |
| FILL-04 | Up to 5 at once, each own tab, cap is a setting | `autofill_tabs` setting in `db.DEFAULTS`; claim-by-UPDATE per free slot (Pattern 2) |
| FILL-05 | Submit detected by listener, job `applied`, answers captured, never clicks Submit | Context-level `expose_binding` + capture-phase `submit`/click listeners in an init script (Pattern 5); never-click guard rules (Pitfalls 3, 4) |
| FILL-06 | linkedin.com / indeed.com: open page + copy-paste answers (D-18 widens to 5 boards) | `core.is_board(url)`; board slot never scans/fills; panel op (Pattern 7) |
</phase_requirements>

## Summary

The whole phase hangs on one fact, proven by experiment (Playwright 1.60.0, real Chrome, this Mac): in the sync API, **page events (bindings, popups, page close) are only delivered while the browser thread is inside a Playwright call**. `time.sleep()` and a blocked `queue.get()` deliver nothing; `page.wait_for_timeout(ms)` or any `evaluate` does. The existing `browser._run` blocks on `q.get()`, so a tab the person is typing in would never report its Submit. The lowest-diff fix leaves `_run` untouched: a small **autofill scheduler thread** (plain daemon thread, like `watcher.py`) polls SQLite and, while there is work or open tabs, submits one `tick(pw)` task at a time to `browser.submit()`. Each tick pumps events (`page.wait_for_timeout(250)`), then advances every open tab's state machine. Details fetches (`fetch_page`) interleave naturally in the same FIFO queue, and all Playwright calls stay on the one thread, literally "fed by a queue.Queue" (FILL-01).

Everything the page tells us (submit, typed answer, "Mark as applied", bar state) arrives through **one context-level `expose_binding`** whose Python callback may only touch in-memory data and sqlite. Calling any Playwright method inside that callback **hangs the thread** (reproduced: process had to be killed). Field discovery is one JS scan per frame that tags each field with `data-jh="<n>"` and returns plain descriptors; Python decides, then acts through `frame.locator('[data-jh="n"]')` (works inside cross-origin iframes, verified). Page text never gets interpolated into selectors or JS.

No new packages are needed: Playwright (`playwright>=1.49,<1.61`, 1.60.0 installed) is already pinned in `api/requirements.txt`. Edge/Chrome channels are already used by `browser.launch_headless`.

**Primary recommendation:** Add `api/autofill.py` (scheduler thread + `tick(pw)` + pure `plan_field()` + DB helpers' glue) and `api/autofill.js` (init script: scan, mark, submit/click/change listeners, bar). Touch `db.py` (cap setting, `fill_reason` column, guarded fill-status writes, D-27 reset, claim), `core.py` (`is_board`), `app.py` (wake on queue, start in `__main__`, share the cover-letter-template read). Leave `browser._run` and `launch_headless` alone; add one `launch_visible(pw, profile_dir)` beside `launch_headless`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Status/reason state, claim, cap, D-27 reset | Database / Storage (`db.py`) | API (`app.py` wake) | Guarded single-statement UPDATEs are the race protection (queue/undo vs worker) |
| Scheduling work to the browser | Backend thread (`autofill.py` scheduler) | `browser.submit` queue | One Playwright thread; scheduler only enqueues |
| Field discovery, label/required/option extraction | Browser page (JS in `autofill.js`) | - | Only the DOM knows labels, `el.labels`, visibility, required |
| Matching field -> value (profile map, `find_answer`, cover letter, CV) | Backend (`autofill.plan_field`, `core.find_answer`) | - | Project rule: logic in Python, never in the page |
| Filling, outlines | Browser thread (Playwright locators + `el.style`) | - | Playwright `fill` fires real input events (React-safe) |
| Submit/typed-answer detection | Browser page (listeners) -> binding -> Python | DB (`save_answer`) | Page signals; Python applies D-22/D-23 rules |
| In-tab bar / copy-paste panel | Browser page (closed shadow DOM) | Backend supplies state via binding | Read-only overlay; data comes from Python on demand |
| Job-board detection | Backend (`core.is_board`) | - | Same place as `never_fetch` |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| playwright (Python, sync API) | 1.60.0 installed; `>=1.49,<1.61` pinned [VERIFIED: api/requirements.txt, `pip list` in .venv] | Persistent headed context, locators, bindings | Already the project's browser layer (Phase 4); no new dependency |
| stdlib `threading`, `queue`, `sqlite3`, `re`, `difflib`, `secrets` | Python 3.9 / 3.12 | Scheduler thread, DB, label normalising, per-process binding name | Ponytail: stdlib first |
| Flask + `db.py` / `core.py` | existing | Settings, queue wake, `find_answer`, `answer_block_reason`, `cover_letter` | Reuse |

### Supporting
None. No `playwright-stealth`, no form-filling libraries, no JS bundles.

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Scheduler thread submitting `tick` tasks | Rewrite `browser._run` with `q.get(timeout=...)` + idle hook | Touches the Phase 4 loop and its 20+ tests; also has to start Playwright lazily from the hook. Rejected: larger diff, same result |
| Tick tasks | One never-returning "autofill task" submitted once | Starves `fetch_page` (details retries) behind it. Rejected |
| `expose_binding` events | Polling every tab with `page.evaluate` each tick | Polling misses a submit that navigates away before the next tick; the binding message is sent before unload. Binding wins; keep a poll only for `page.is_closed()` |
| `data-jh` tagging | Building CSS/XPath selectors from labels | Labels are untrusted page text; tagging by index avoids selector injection and duplicate-label ambiguity |

**Installation:** none (`api/requirements.txt` already lists `playwright>=1.49,<1.61`). Browsers are the installed Edge/Chrome via channels, never a Playwright download (Phase 4 D-15).

**Version verification:** `.venv/bin/pip list` -> `playwright 1.60.0`, `pytest 8.4.2`, `Flask 3.1.3` [VERIFIED: .venv pip list this session].

## Package Legitimacy Audit

No new external packages are installed by this phase. `playwright` is already pinned in `api/requirements.txt` and in use since Phase 4. The package-legitimacy gate is not applicable.

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 Flask request                         autofill scheduler thread (plain daemon)
 POST /api/jobs/<id>/queue --WAKE.set()--> loop: WAKE.wait(2s)
                                              |  busy? = open slots OR queued rows in DB
                                              v  yes
                                       fut = browser.submit(tick)   (wait for previous tick first)
                                              |
        ======== browser.py queue.Queue (FIFO, one Playwright thread) ========
                 [details fetch_page task] [tick] [tick] [details task] [tick] ...
                                              |
                                              v   tick(pw), on the browser thread
   +--------------------------------------------------------------------------+
   | 0. ensure context (launch_persistent_context, headed) - only if work     |
   | 1. pump:  any_page.wait_for_timeout(250)  <-- binding/popup/close events |
   |           delivered here into in-memory lists                             |
   | 2. reap:  closed tabs -> status queued (D-03); externally skipped -> free |
   |           applied/saved events -> DB writes (D-22/23/24)                  |
   | 3. start: free = cap - len(slots); claim queued rows (UPDATE ... queued)  |
   |           open tab, goto; board? -> needs_input + panel, no scan          |
   | 4. step each slot (stage machine, per-slot try/except Error):             |
   |      open -> maybe click Apply (only if no form, never in a <form>)       |
   |      watch -> every ~2 s fingerprint frames; new fields? scan -> plan ->  |
   |               fill -> outline -> status ready|needs_input + reason       |
   |      no form after 30 s -> "Couldn't find the application form"           |
   +--------------------------------------------------------------------------+
        ^ page JS (autofill.js, init script in every frame of every page)
        |   submit / click(non-form button) / change listeners
        |   --> window[BINDING](op, payload)  --> Python callback (memory only!)
        |   closed-shadow-DOM bar  <-- state returned from callback
        v
 SQLite jobs.status / fill_reason, unanswered, answers (save_answer)
```

### Recommended Project Structure
```
api/
├── autofill.py        # scheduler thread, tick(pw), Slot, plan_field(), handlers
├── autofill.js        # init script: scan(), mark(), collect(), listeners, bar (read as UTF-8 text)
├── browser.py         # + launch_visible(pw, profile_dir); _run / submit untouched
├── core.py            # + BOARD_DOMAINS, is_board(url)
├── db.py              # + autofill_tabs default, fill_reason column, fill_set/claim/reset helpers
├── app.py             # queue route wakes autofill; __main__ starts it; cover-letter text helper shared
├── tests/form_a.html, tests/form_b.html     # PLAN.md fixtures (+ a multi-page and an iframe page)
└── test_autofill.py   # plain-assert script, same style as test_details.py
```

### Pattern 1: Scheduler thread + `tick(pw)` tasks (FILL-01)
**What:** `autofill._loop` (daemon thread, started only from `app.py` `__main__` next to `watcher.start()`, so test imports never start it) waits on `WAKE` with a 2 s timeout. If `slots` is non-empty or the DB has a `queued` row it calls `browser.submit(tick).result(timeout=120)`, one at a time, no sleep between ticks while slots exist (the 250 ms pump inside `tick` is the pacing). When idle it submits nothing and Playwright is never started.
**Why:** `_run` is untouched; details fetches run between ticks; a Playwright start failure surfaces as `BrowserUnavailable` through the Future exactly as for Phase 4.
**State ownership:** `slots` (dict job_id -> Slot), `PAGES` (Page -> Slot), `ctx` live **only on the browser thread**. The scheduler reads `len(slots)` only (benign).
```python
# Source: derived from api/browser.py submit() + experiments in this session (Playwright 1.60.0)
def _loop():
    while True:
        WAKE.wait(IDLE_SECONDS); WAKE.clear()
        while _busy():                      # open tabs, or a queued row exists
            try:
                browser.submit(tick).result(timeout=120)
            except browser.BrowserUnavailable:
                log.warning("Autofill browser unavailable"); time.sleep(browser.START_RETRY_SECONDS); break
            except Exception:
                log.exception("Autofill tick failed"); time.sleep(5)
```
`tick` must `try/except playwright.sync_api.Error` **per slot** (a page navigating mid-`evaluate` raises "Execution context was destroyed"; that must not abort other tabs).

### Pattern 2: Cap and claim without races (FILL-04, D-26, D-27)
- Setting `autofill_tabs` (int, default 5) added to `db.DEFAULTS` (so `GET/PUT /api/settings` and `test_api`'s `== db.DEFAULTS` checks pick it up automatically). Extend `_clean`'s existing int branch with a floor of 1 and a ceiling (recommend 10) the same way `_poll_minutes` gets its floor.
- Read the cap each tick (`db.get_settings(conn)["autofill_tabs"]`) so a settings change applies live.
- Claim one row at a time: `UPDATE jobs SET status='filling', fill_reason='', status_changed_at=datetime('now') WHERE id=(SELECT id FROM jobs WHERE status='queued' ORDER BY score DESC, id LIMIT 1) AND status='queued'`, check `rowcount == 1`. A concurrent `undo` (`queued -> new`) then either wins before the claim (claim picks the next) or the claim wins and `undo` gets a 409 from `set_status`. [VERIFIED: api/db.py `TRANSITIONS`/`set_status` only touch `status IN (allowed)`]
- Highest score first matches how the jobs list is ordered (`ORDER BY score DESC, id DESC` in `list_jobs`); use `score DESC, id ASC` so older queued jobs go first on ties.
- D-27 reset, called once from the scheduler start (not `init_db`, which tests call repeatedly): `UPDATE jobs SET status='queued', fill_reason='' WHERE status IN ('filling','ready','needs_input')`. **Do not touch `status_changed_at`** so the weekly "queued" stat keeps the original queue time.
- Guarded fill-status writer (all worker writes go through it; `rowcount == 0` means "someone (Phase 6 skip) changed it: free the slot and close the tab"):
```python
def fill_set(conn, job_id, to, reason=""):   # to in ('queued','ready','needs_input','applied')
    with conn:
        return conn.execute("UPDATE jobs SET status=?, fill_reason=?, status_changed_at=datetime('now')"
                            " WHERE id=? AND status IN ('filling','ready','needs_input')",
                            (to, reason, job_id)).rowcount == 1
```
- Reason storage (Claude's discretion, recommended): new column `fill_reason TEXT NOT NULL DEFAULT ''` via the same guarded `ALTER TABLE` pattern already in `init_db` [VERIFIED: api/db.py:77-79 `if "details_status" not in [r[1] for r in conn.execute("PRAGMA table_info(jobs)")]:` ... `ALTER TABLE jobs ADD COLUMN details_status TEXT NOT NULL DEFAULT 'pending'`]. `job_dict` returns `dict(row)` so the column reaches `GET /api/jobs` and `GET /api/jobs?status=needs_input` with **no route change** [VERIFIED: api/db.py:152-157, api/app.py:187-192]. `STATUSES` already contains every status needed: `STATUSES = ("new", "dismissed", "queued", "filling", "ready", "needs_input", "applied", "skipped")` [VERIFIED: api/db.py:288].

### Pattern 3: One scan per frame, tag by index, plan in Python (FILL-02/03, D-10..D-17)
**Scan (JS, per frame, called with `frame.evaluate("__jhScan()")`)** returns a list of plain descriptors and sets `data-jh="<n>"` on each fillable element:
`{i, kind: text|textarea|select|radio|checkbox|file|widget, label, group_label, options[], required, empty, name, autocomplete, type}`.
- Skip: `type=hidden|submit|button|image|reset|password`, disabled/readonly, not visible (`offsetParent`/`getClientRects`), and **never include password inputs** (login-wall detection uses their presence, but they are neither filled nor captured).
- Label resolution order: `aria-labelledby` text -> `el.labels` (covers `label[for]` and wrapping label) -> `aria-label` -> radio-group `fieldset > legend` / `[role=radiogroup]` label -> `placeholder` -> `name`/`id` as last resort. Radios/checkbox groups are grouped by `name`; one descriptor per group with `options` = each option's label text.
- Required: `el.required || aria-required="true" || /\*|\(required\)/i` in the label text (D-14 asks for exactly this set).
- Custom widgets (`role=combobox|listbox`, `contenteditable`, `[aria-haspopup]`, text inputs with `role=combobox`): return `kind: "widget"` -> red, never filled (D-12; `ponytail:` comment: "native fields only, custom comboboxes need per-ATS code; add a Workday/React-Select handler if too many land in needs_input").
- Empty check (D-11): text/textarea `value.trim()===""`, select = selected index 0 or empty value, radio = no one checked in group, checkbox = unchecked, file = `files.length===0`.

**Plan (Python, pure, unit-testable with no browser):** `plan_field(desc, profile, answers, cv_name, cover_text) -> dict(action, value, outline, learn)`. Order (first hit wins):
1. not empty -> skip, no outline (D-11)
2. `kind == "widget"` -> outline red
3. `file`: label/name matches `cv|resume|curriculum` -> CV path if `db.cv_file_name()` else red + reason (D-17); matches `cover` -> red (D-16); other file -> red
4. `textarea`/`text` whose label matches `cover letter|covering letter` -> cover text (D-16) [textarea only; a short text input is not a letter]
5. profile map by `autocomplete` attribute first (`given-name`, `family-name`, `name`, `email`, `tel`, `url`), then by `type=email|tel`, then by label keywords (`first name`, `last name|surname`, `full name|your name|name`, `email`, `phone|mobile|telephone`, `linkedin`)
6. `core.find_answer(label, answers, options or None)` (ratio 1.0 = exact -> no outline; `< 1.0` -> amber, D-13); for select/radio the returned `option` is the value to choose
7. nothing -> red; if `required`, record in `unanswered` (D-15)

Profile has only `name` (full), `email`, `phone`, `linkedin`, `skills` [VERIFIED: api/db.py:419 `PROFILE_DEFAULTS = {"name": "", "email": "", "phone": "", "linkedin": "", "skills": []}`], so first/last are derived by splitting `name` on whitespace (first token / rest). Empty profile value -> treat as "no value" (falls through to answers, then red).

**Act:** `frame.locator('[data-jh="%d"]' % i)` then `.fill(value)` / `.select_option(label=option)` / `.check()` / `.set_input_files(path)`. Set `context.set_default_timeout(5000)` so a bad field costs 5 s, not 30 s. Wrap each field in its own try/except `Error` -> that field becomes red.
**Mark (JS):** `frame.evaluate("__jhMark(spec)")` where spec = `[{i, color: 'red'|'amber'|null, filled: value}]`. It sets `el.style.outline`, `el.dataset.jhState`, and remembers the filled value (`el.dataset.jhFilled`) for D-22. Use `el.style.*` (CSSOM), not `setAttribute("style")` or injected `<style>` text, to stay clear of strict CSP (experiment: pages with `style-src 'self'` accepted the CSSOM writes).

**Status after a pass:** `needs_input` if any *required* field is red/unfilled or CV required-but-missing; else `ready`. Reason string: `"Needs: " + ", ".join(first 3 unfilled required labels)` (PLAN.md "Needs your input: visa sponsorship"), or D-17 / D-08 / D-09 / D-19 strings verbatim.

**Fingerprint to avoid refilling forever (D-07/D-08/D-09):** every ~2 s per slot, `frame.evaluate("__jhSig()")` per frame (URL path + count and names of fillable fields + presence of password). Run a scan/fill pass only when the signature changed since the last pass. Because D-11 fills only empty fields, a pass on a changed page is safe; a person's deliberate edits are never overwritten.

### Pattern 4: Reaching the form (D-05..D-09)
Stage machine per slot, advanced by tick (never blocking more than the `goto` timeout, 20 s like `browser.GOTO_TIMEOUT_MS`):
1. `open`: `page.goto(url, wait_until="domcontentloaded")`. A navigation error leaves the tab open and the job `needs_input` "Page did not load".
2. After load, if the scan finds **no fillable form** (< 2 text-ish fields and no file input) look for an Apply control: visible `a[href]` or `button`/`[role=button]` whose own text matches `^\s*(apply|apply now|apply here|apply for this (job|role|position)|start (your )?application)\s*$` and **not** `/submit|send|next|continue|save/i`, **not `type=submit`, and not inside any `<form>`**. Click it **once per slot**. Then pump ~1.5 s and check `NEW_PAGES` (filled by `ctx.on("page")`, which appends only). If a new page whose `opener()` is the slot's page appeared, adopt it (map it to the same slot, close the listing tab) (D-06).
3. `watch`: fingerprint loop above. If nothing fillable appears within 30 s (monotonic from slot start) -> `needs_input` "Couldn't find the application form" (keep watching, D-09). If a password input is present and fillable fields are < 2 -> "Log in to continue" (D-08). Both reasons clear automatically on the next pass that finds a form.

### Pattern 5: Binding-based submit/typed/save detection (FILL-05, D-20..D-24)
- **One** `ctx.expose_binding(BINDING, handler)` on the context [VERIFIED: experiment: works for pages opened later, popups, and cross-origin iframes; `source["page"]`, `source["frame"]` available, top frame has `parent_frame is None`]. Use a per-process random name `BINDING = "__jh" + secrets.token_hex(6)` substituted into `autofill.js` before `ctx.add_init_script(...)`, so hostile page scripts cannot guess it (the binding can return profile/answers to a caller).
- Handler `handler(source, op, payload=None)` rules: **look up `PAGES.get(source["page"])`; if untracked return `None`** (the init script then draws no bar; this is how popups/pages the person opens manually stay untouched). **Never call a Playwright method in it** (see Pitfall 1). Reading/writing `Slot` memory and sqlite is fine. Validate `op in {"state","submit","typed","save","applied","panel"}` and payload types/length; ignore everything else.
- In-page listeners (all capture-phase, all ignore `!event.isTrusted`):
  - `submit` event anywhere -> `op="submit"` with `collect()` payload. (`submit` only fires after native validation passes, so a click on a Submit button with invalid fields does *not* count, which is why clicks inside a `<form>` are not separately counted.)
  - `click` on `button | input[type=submit|button] | [role=button]` that is **not inside a `<form>`** and **not an `<a href>`**, whose text matches `/\b(submit|send|apply)\b/i` and not `/\b(next|continue|save|back|previous)\b/i`, and only if the frame has >= 2 tagged fields (SPA submit, D-20/D-21). An `<a>` "Apply" on a listing must never count.
  - `change` on tagged fields -> `op="typed"` `{label, value, state}` so multi-page typed answers accumulate in `slot.typed` before page unloads.
- `collect()` returns `[{label, value, state, filled, kind}]` for every element with `data-jh-state` red/amber (never password; never file; never the cover-letter textarea; skip checkbox/radio groups with no selection).
- **Capture rule in Python (D-22/D-23):** for each item: red + non-empty value -> candidate; amber + `value != filled` -> candidate; otherwise skip. `db.save_answer(conn, label, value, field_type, "learned", company=job["company"])` inside `try/except ValueError` (that is the D-12 save-blocking rule: `"Not saved: " + reason`). `save_answer` is an upsert with last-write-wins and also deletes the matching `unanswered` row [VERIFIED: api/db.py:370-386 `ON CONFLICT(question) DO UPDATE SET answer = excluded.answer`, `DELETE FROM unanswered WHERE question = ?`], which gives D-23 for free.
- On `submit`: capture, `fill_set(conn, id, "applied")`, mark slot `done` (D-24: tick removes it from `slots` and `PAGES` and does **not** close the tab; the cap frees at once).
- "Save my answers" (`op="save"`): same capture, returns `{saved: n, skipped: [{question, reason}]}` for the bar to show. "Mark as applied" (`op="applied"`): capture + applied (covers D-21 SPA misses).
- **Suppress self-triggers:** set `slot.clicking = True` around our own Apply click; the handler ignores `submit`/`typed` while it is set (Playwright's CDP clicks are trusted events, so `isTrusted` cannot tell them apart).

### Pattern 6: Persistent headed context (D-01/D-02/D-03)
```python
# Source: experiments in this session, Playwright 1.60.0, macOS Chrome; API per
# https://playwright.dev/python/docs/api/class-browsertype#browser-type-launch-persistent-context
def launch_visible(pw, profile_dir):       # beside launch_headless; same channel loop and error handling
    for channel in CHANNELS:
        try:
            return pw.chromium.launch_persistent_context(
                str(profile_dir), channel=channel, headless=HEADLESS_VISIBLE_FOR_TESTS is False,
                no_viewport=True, timeout=LAUNCH_TIMEOUT_MS)
        except Error as e: ...             # same MISSING_MARKS / BrowserUnavailable handling as launch_headless
```
- Profile dir: `db.cv_dir() / "browser-profile"` (`cv_dir()` is `Path(db_path()).parent`, which is `api/data`, gitignored, and a temp dir under tests) [VERIFIED: api/db.py:443-444, .gitignore line `api/data/`].
- `no_viewport=True` so the window is the real window size, not a fixed 1280x720.
- A persistent context already has **one `about:blank` page** [VERIFIED: experiment: `pages at launch 1 about:blank`]: use it for the first job instead of leaving a stray blank tab.
- Closing: `page.on("close")` and `ctx.on("close")` handlers only set flags/append (no API calls). Closing the whole window closes **pages first, then the context** [VERIFIED: experiment: `close order ['page', 'ctx']`], so reap pages as "tab closed -> queued" and, when the context is gone, drop `ctx` so the next tick relaunches.
- Do **not** attach `core.fetchable`/`_guard` routing to the visible context: `fetchable` refuses linkedin/indeed (`NEVER_FETCH_DOMAINS = ("linkedin.com", "indeed.com")`, `never_fetch`) and the person must be able to open job-board pages. Instead gate only the **job URL we navigate to** with `core.http_url(url)` (http/https to a public host; allows loopback only when tests set `core.ALLOW_PRIVATE_HOSTS = True`) [VERIFIED: api/core.py:46, 54-74]. A non-http(s) or private-host URL -> `needs_input` "Link is not a public web page", no tab.

### Pattern 7: Job boards (FILL-06, D-18, D-19, D-25)
- Add to `core.py` next to `never_fetch`: `BOARD_DOMAINS = ("linkedin.com", "indeed.com", "reed.co.uk", "cv-library.co.uk", "totaljobs.com")` and `is_board(url)` using the same host/suffix logic as `never_fetch` (`host == d or host.endswith("." + d)`). Also treat `job["source"] in ("linkedin", "indeed", "cv-library", "totaljobs", "reed")` as board (alert parser source names are `"linkedin"`, `"cv-library"`, `"totaljobs"`; API source `"reed"`) [VERIFIED: api/alerts.py:187,260,275; api/sources.py:108].
- A board slot: open the tab, register it in `PAGES`, set `needs_input` + `"Job board: copy answers from the panel"`, **never scan, never click Apply, never fill**. It counts against the cap (D-19) and ends only when the person marks applied/closes the tab/submits (a `submit` event on a board page may still be reported; that is fine).
- Panel data comes back only for `op="panel"` from a **top-frame** call on a board slot: `{profile: [(label, value)...], answers: [(question, answer)...non-empty], cover: text}`. Cover text uses the same template logic as `GET /api/jobs/<id>/cover-letter`; that logic currently lives inline in `app.py` [VERIFIED: api/app.py:297-300 `template = db.get_settings(conn)["cover_letter_template"]` ... `DEFAULT_COVER_LETTER.read_text(encoding="utf-8")`]. Move it into one function (`db.cover_letter_text(conn, job)`) and call it from both the route and `autofill`, because `autofill` importing `app` would be circular.
- Copy button: `navigator.clipboard.writeText(text)` with a fallback to a temporary `<textarea>` + `document.execCommand("copy")` (the Clipboard API needs a secure context and user activation; fixture pages on `http://127.0.0.1` are secure contexts in Chromium, other http pages are not) [ASSUMED: Chromium secure-context rules, verify at the human check].

### Pattern 8: The in-tab bar (D-25)
Built in `autofill.js` on `DOMContentLoaded`, **top frame only**: a fixed `div` host with a **closed shadow root**, styled with a constructed stylesheet (`new CSSStyleSheet(); replaceSync(...); shadow.adoptedStyleSheets = [sheet]`) which a strict `style-src` CSP does not block (experiment ran under `style-src 'self'` without error; visual rendering should be eyeballed once at the human check). It calls `await window[BINDING]("state")`; `null` -> remove the bar. Re-rendering after a status change: Python can't push (no API calls from handlers), so the bar re-asks `state` every ~2 s with `setInterval` (cheap in-memory lookup; stops when the binding returns null). The bar never calls `.click()`/`.value=` on page elements; it only reads via `collect()`.

### Anti-Patterns to Avoid
- **Blocking waits on the browser thread** (`time.sleep`, a bare `q.get()`) while tabs are open: events pile up undelivered. Always pump with `page.wait_for_timeout`.
- **Any Playwright call inside a binding / `on(...)` callback** - deadlock (Pitfall 1).
- **Clicking something to "advance"**: Apply link only; never Submit/Next/Continue/Save.
- **Interpolating page text into JS or selectors.** Pass data as `evaluate(fn, arg)` arguments; select by `data-jh` index.
- **Using `fetchable`/`_guard` on the visible context** (blocks LinkedIn/Indeed tabs and every private-IP fixture).
- **Writing to jobs with an unguarded `UPDATE ... WHERE id=?`** from the worker (would resurrect a skipped/undone job).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Fuzzy question matching + Yes/No/option mapping | New matcher | `core.find_answer(label, answers, options)` / `db.find_answer` | Phase 3 D-10/D-11, already tested; returns `ratio`, `option` |
| "Don't save company/too long answers" | Own checks | `db.save_answer` (calls `core.answer_block_reason`) | One rule, raises `ValueError("Not saved: ...")` |
| Cover letter text | Template code | `core.cover_letter(profile, job, template)` | PROF-05 |
| Stable question key | Own lowercasing | `core.normalise` (also used by `save_answer`/`unanswered`) | Same key space as `answers` and Phase 6 |
| Typing into inputs | JS `el.value = ...` | Playwright `locator.fill` / `select_option` / `check` / `set_input_files` | Fires real input/change events so React-controlled forms accept it |
| CV storage path | New path logic | `db.cv_file_name()` + `db.cv_dir()` | Fixed-name kept CV (Phase 3 D-03) |
| Thread-safe browser access | Locks | `browser.submit()` queue | The project's single-thread guarantee |
| Public-URL safety check | New regex | `core.http_url` | Already blocks `file:`, localhost, LAN, inet_aton shorthand |
| DB claim/race handling | Python-side locks | Single-statement guarded `UPDATE ... WHERE status IN (...)` + `rowcount` | Same idiom as `set_status` |

**Key insight:** the only genuinely new logic is (a) event pumping with one thread, (b) DOM label/required extraction, (c) the never-click-submit guard rules. Everything else is composition of Phase 3/4 functions.

## Runtime State Inventory

> Not a rename/refactor phase, but it adds startup mutation of existing rows, so the state categories are answered explicitly.

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | `jobs` rows already in `filling`/`ready`/`needs_input` can exist only after this phase ships (nothing writes them today; `set_status` only produces new/dismissed/queued) | D-27 start-up UPDATE (code), no data migration. New column `fill_reason` added by guarded ALTER |
| Live service config | None - verified: no external service references job statuses | none |
| OS-registered state | None - no scheduled tasks; `Start.bat` does not exist yet (UI-05, v2) | none |
| Secrets/env vars | None new. Browser profile folder holds site cookies (logins) under `api/data/browser-profile/` | gitignored via `api/data/`; document that deleting it logs the person out |
| Build artifacts | None. Playwright browsers are not downloaded (channels) | none |

## Common Pitfalls

### Pitfall 1: Calling Playwright from a binding callback deadlocks
**What goes wrong:** the browser thread hangs forever; every later `browser.submit()` times out.
**Why:** sync-API callbacks run inside the dispatcher fiber; a nested sync call waits on the same dispatcher. [VERIFIED: experiment: a binding callback doing `source["page"].evaluate("1+1")` hung the process; had to be killed]
**How to avoid:** handlers only mutate `Slot`/lists and sqlite; the tick does all Playwright work. Same for `page.on("close")` / `ctx.on("page")` handlers (append only).
**Warning signs:** `fut.result(timeout=120)` timing out in the scheduler; a test that never finishes.

### Pitfall 2: Events are not delivered unless the thread is inside Playwright
**What goes wrong:** Submit by the person is only noticed seconds later (or after the next unrelated task); closed tabs not seen.
**Why:** [VERIFIED: experiment: `time.sleep(1.0)` after a page-side binding call delivered nothing; `page.wait_for_timeout(50)` delivered it]
**How to avoid:** each tick starts with `page.wait_for_timeout(250)` on any live page. If no page is alive (all closed) skip the pump and only run reaping. Note: during a long `fetch_page` task (<= 60 s) ticks wait; submit events are queued by Playwright and delivered on the next tick.

### Pitfall 3: The app must never click Submit - including by "Apply"
**What goes wrong:** on a page that is already the application form, a control labelled "Apply" is the submit button; clicking it submits the application.
**How to avoid:** click an Apply control only when the page has **no fillable form** (< 2 text-ish fields, no file input), the control is `a[href]` or `button`/`[role=button]` that is **not `type=submit` and not inside a `<form>`**, and its text matches the allow-list and fails the deny-list (`submit|send|next|continue|save`). Test it: a fixture whose form has `<button type="submit">Apply</button>` must stay unsubmitted (the fixture server counts POSTs; assert 0).
**Warning signs:** any POST reaching the fixture server before the test itself clicks.

### Pitfall 4: False "applied" detections
**What goes wrong:** the person (or our own Apply click) triggers the click listener on a listing page "Apply" link, or a Submit click with failed validation marks the job applied.
**How to avoid:** count only `submit` events plus clicks on non-link, non-form buttons in a frame that has >= 2 tagged fields; ignore untrusted events; suppress while `slot.clicking`. An `<a>` never counts. (`submit` events fire only after validation passes [ASSUMED: HTML form submission algorithm; add a fixture with a `required` empty field and assert no applied].)

### Pitfall 5: Page-controlled data reaching privileged code
**What goes wrong:** a site's own script calls the binding to forge `applied`/`save` or read the panel (profile + saved answers incl. equal-opportunity answers).
**How to avoid:** random per-process binding name; panel data only to a top-frame `panel` op on board slots; `typed`/`save` payloads validated (list of <= 100 items, strings only, label <= `core.MAX_QUESTION_CHARS`, value <= 2000 chars) and routed through `save_answer`, whose 300-char and company rules already bound the damage. Accept the residual risk with a `ponytail:` comment (a hostile page that finds the name can mark its own job applied or add a saved answer the person can delete on the Profile page).

### Pitfall 6: Re-filling or double-counting
**What goes wrong:** `times_seen` inflates every scan; a field the person cleared gets refilled.
**How to avoid:** `slot.counted` set of normalised labels per job so `unanswered.times_seen` rises once per job (not per scan); pass only on a changed signature; D-11 skips non-empty fields. Upsert: `INSERT INTO unanswered (question) VALUES (?) ON CONFLICT(question) DO UPDATE SET times_seen = times_seen + 1, last_seen = datetime('now')` [VERIFIED: schema `unanswered(question TEXT NOT NULL UNIQUE, times_seen INTEGER NOT NULL DEFAULT 1, last_seen ...)` api/db.py:49-54]. Skip the upsert for questions that now have a non-empty saved answer.

### Pitfall 7: Radio/checkbox grouping and "Yes/No" mapping
**What goes wrong:** one descriptor per radio button asks the same question N times; label of a radio is its option text, not the question.
**How to avoid:** group by `name` in the scan; question label = legend / group label; `options` = option labels; pass `options` to `find_answer` so a saved "Yes, I do" maps onto `Yes` (`core.map_option` already handles polarity and fuzzy) and return `None` rather than guess. Checkbox groups with several boxes: treat as `widget` (red) unless it is a single consent checkbox whose label matches a saved yes/no answer. `ponytail:` note.

### Pitfall 8: Session-only cookies may not survive a browser restart
**What goes wrong:** the person logs in, closes the window, and must log in again (D-02 promises persistence).
**Why:** [ASSUMED: Chromium drops session (no-expiry) cookies when the browser closes; sites using "remember me" persist theirs]. Not fixable by us; tell the person in the Phase 5 human check, do not add cookie-hacking code.

### Pitfall 9: Windows PC differences cannot be tested here
`CHANNELS = ("msedge", "chrome")` order is Edge first (Windows default); macOS dev box has Chrome only (`msedge` not found, Chrome.app present [VERIFIED: `which`/`ls /Applications` this session]). Read files with `encoding="utf-8"` (project already does for the cover letter). Tab-close detection and `launch_persistent_context` on Edge are [ASSUMED] to behave as on Chrome; the end-of-phase human check on the Windows PC (project's `Start.bat` check is already planned for the PC) should cover it.

### Pitfall 10: `GET /api/settings == db.DEFAULTS` and `test_api` expectations
Adding `autofill_tabs` to `DEFAULTS` is picked up by `test_api`'s equality assertions [VERIFIED: api/test_api.py:109,156 `assert c.get("/api/settings").get_json() == db.DEFAULTS`], but any test that builds an explicit settings dict must be checked. Importing `app` must not start the autofill thread (only `__main__`).

### Pitfall 11: Browser unavailable
If neither Edge nor Chrome can start, `launch_visible` raises `BrowserUnavailable`. **Recommended default (Claude's discretion):** leave jobs `queued` (nothing claimed before the context exists), log one warning, back off `START_RETRY_SECONDS`, retry. Do not mark jobs `needs_input` for an environmental failure the person cannot fix per job. Flag as Open Question 2 since there is no UI to show it.

## Code Examples

### Pumping and reaping inside one tick (sketch)
```python
# Source: derived from experiments e1/e2 in this session (Playwright 1.60.0)
def tick(pw):
    global ctx
    conn = db.connect()                       # sqlite connections belong to their thread (watcher.py does the same)
    try:
        if ctx is None and not _queued(conn): return
        if ctx is None: ctx = _open_context(pw)          # headed, persistent, binding + init script installed
        live = [p for p in ctx.pages if not p.is_closed()]
        if live: live[0].wait_for_timeout(PUMP_MS)       # delivers bindings, popups, close events
        _reap(conn)        # tab closed -> fill_set(queued); fill_set()==False -> job skipped elsewhere -> close tab
        _start(conn)       # claim up to cap, open tabs
        for slot in list(slots.values()):
            try: _step(conn, slot)
            except Error: log.exception("Autofill step failed for job %s", slot.job["id"])
    finally:
        conn.close()
```

### Init script skeleton (`autofill.js`, placeholder `__BINDING__` replaced in Python)
```javascript
// Source: patterns verified in experiments e1/e3 (closed shadow root + adoptedStyleSheets; capture submit listener)
(function () {
  const call = (op, payload) => window.__BINDING__(op, payload);
  document.addEventListener('submit', e => { if (e.isTrusted) call('submit', collect()); }, true);
  document.addEventListener('change', e => {
    const el = e.target; if (e.isTrusted && el.dataset && el.dataset.jhState) call('typed', one(el));
  }, true);
  window.__jhScan = () => { /* tag + describe fields: see Pattern 3 */ };
  window.__jhMark = spec => { /* el.style.outline, dataset.jhState / jhFilled */ };
  window.__jhSig  = () => { /* url path + field count + names + has password */ };
  window.__jhCollect = collect;
  if (window.top === window)
    document.addEventListener('DOMContentLoaded', async () => {
      const s = await call('state'); if (!s) return; /* build closed-shadow bar, poll state every 2s */
    });
})();
```

### Fixture server for tests (existing pattern)
`test_details.py` already runs a `ThreadingHTTPServer` on `127.0.0.1:0` with `core.ALLOW_PRIVATE_HOSTS = True`; reuse that approach, serving `api/tests/form_a.html` etc., and a `/post` route that counts requests (the "nothing auto-submitted" assertion) [VERIFIED: api/test_details.py:1-70].

## State of the Art

| Old Approach | Current Approach | Impact |
|--------------|------------------|--------|
| `page.wait_for_timeout` as a "sleep" in tests | In sync API it is also the event pump | Required here: it is how bindings/popups/close arrive |
| `launch()` + new context | `launch_persistent_context(user_data_dir, channel=..., headless=False, no_viewport=True)` | One real window, persistent logins |
| `expose_function` (page-level, per page) | `context.expose_binding` (context-wide, includes popups; `source` gives page/frame) | One registration for all tabs and iframes |

**Deprecated/outdated:** none relevant; `playwright` pin `<1.61` is the project's own ceiling.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Chromium drops session-only cookies on browser close, so some logins won't persist (Pitfall 8) | Pitfalls | Person re-logs in more often; D-02 expectation to set at human check |
| A2 | Native `submit` event fires only after constraint validation passes | Pattern 5 / Pitfall 4 | A failed-validation click would mark applied; mitigated by a fixture test (Wave 0) |
| A3 | Clipboard API needs secure context + user gesture; fallback `execCommand` works on http pages | Pattern 7 | Copy buttons fail on some pages; check at human check |
| A4 | Edge persistent-context + page-close behaviour on Windows matches Chrome on macOS | Pitfall 9 | D-03 (tab closed -> queued) may misfire on Windows; verify on the PC |
| A5 | Playwright returns the same `Page` Python object per tab, so `PAGES[source["page"]]` identity lookups work | Pattern 5 | Binding lookups return None (no bar, no submit detect); experiment e1 compared `opener() == page` True, but add a test asserting the lookup |
| A6 | Closed-shadow bar renders correctly under strict CSP (constructed stylesheet) | Pattern 8 | Cosmetic; "bar" invisible on some sites; eyeball at human check |
| A7 | Cap ceiling 10 and 250 ms pump / 2 s fingerprint interval are sensible defaults | Patterns 1-3 | Tuning only |

## Open Questions (RESOLVED)

1. **Does the person need a "queue is paused / browser missing" signal?** RESOLVED: no UI signal this phase. Jobs stay `queued`, nothing is claimed, a warning is logged on each try and the autofill thread retries after `browser.START_RETRY_SECONDS`. A start failure recovers on a later retry; a browser installed while the app runs needs an app restart, because `launch_visible` keeps the Phase 4 `_unavailable` memo. Adopted in 05-01 (truths, `test_browser_unavailable_keeps_queued`); the person confirms it at the 05-05 human check, step 12.
   - Known: no UI in Phase 5/6; jobs just stay `queued` if Edge/Chrome can't start.
   - Unclear: whether a silent stall is acceptable.
   - Recommendation: log + retry; surface via the existing `GET /api/watcher`-style status only if the planner wants a one-line `autofill.status()` (cheap); otherwise defer.
2. **Reason for browser failure on a claimed job.** RESOLVED: the browser context is opened in `tick` before any claim, so a `BrowserUnavailable` propagates before `claim_next` and no job is ever stranded in `filling` (05-01 Task 1, `test_browser_unavailable_keeps_queued`).
   - Recommendation: don't claim before the context exists (so no job is ever stranded in `filling`).
3. **Phase 6 hook (QUEUE-03: answering fills every open form).** RESOLVED: not built in Phase 5. `slots` and `plan_field` stay structured (one plan per field, one pass per slot) so Phase 6 can add the re-fill pass; no `fill_answer` function is planned here.
   - Recommendation: keep `slots` + `plan_field` structured so Phase 6 can add `browser.submit(lambda pw: autofill.fill_answer(question, answer))` that re-runs a pass over matching red fields; do not build it now.
4. **Where to wake the worker.** RESOLVED: `autofill.WAKE.set()` in `job_action` after a successful queue action, plus the 2 s poll (05-01 Task 2, `test_queue_wakes_autofill`). Recommend `autofill.WAKE.set()` in `job_action` when `action == "queue"` (one line) in addition to the 2 s DB poll; polling alone also satisfies D-04.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | all | yes | 3.9.6 (.venv); target 3.12 | - |
| playwright (Python) | FILL-01..06 | yes | 1.60.0 | - |
| Google Chrome (macOS dev) | live browser tests, headed launch | yes | /Applications/Google Chrome.app; headed and headless persistent launch both worked | tests skip when no browser (existing pattern: `print("live browser: skipped (...)")`) |
| Microsoft Edge | Windows target (first in `CHANNELS`) | no (not on this Mac) | - | Chrome via `CHANNELS` |
| Windows PC | human check of Edge behaviour | not here | - | verify at end-of-phase human check |
| pytest | optional | yes 8.4.2 | - | project tests are plain-assert scripts (`python test_x.py`) |
| Node / UI build | not needed (no UI work) | - | - | - |

**Missing dependencies with no fallback:** none for development.
**Missing dependencies with fallback:** Edge (Chrome used); Windows verification deferred to the human check.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Plain `assert` scripts run as `python <file>` (project convention: `test_core.py`, `test_details.py`, `test_api.py`); `pytest` 8.4.2 is installed but unused |
| Config file | none |
| Quick run command | `cd api && ../.venv/bin/python test_autofill.py` |
| Full suite command | `cd api && for f in test_core test_api test_watcher test_gmail test_details test_autofill; do ../.venv/bin/python $f.py || exit 1; done` (test_ui_smoke needs the built UI; run when UI files change) |

Live-browser tests follow `test_browser_retry_live`: probe for a browser, print `skipped` and return when `BrowserUnavailable`. Set a module flag (`autofill.HEADLESS = True`) so CI-style runs do not pop windows; production default is headed.

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| FILL-01 | All Playwright calls on one thread; scheduler only enqueues; a details `fetch_page` task between ticks still works | integration (live) | `python test_autofill.py` (`test_single_thread_ticks_and_details`) | Wave 0 |
| FILL-01 | `_run`/`submit` unchanged (Phase 4 tests still pass) | regression | `python test_details.py` | exists |
| FILL-02 | Form B filled from profile + answers + cover letter; Form A has no cover letter filled | live fixture | `test_form_a_needs_visa`, `test_form_b_ready` | Wave 0 |
| FILL-02 | `plan_field` order: filled->skip, widget->red, cv, cover, profile map, exact vs fuzzy (amber) | unit (no browser) | `test_plan_field_*` | Wave 0 |
| FILL-03 | Ends `ready`/`needs_input` with reason; red outline on unknown, amber on fuzzy, none on exact/profile; optional unfilled does not block ready | live fixture | `test_outlines_and_status` | Wave 0 |
| FILL-03 | Only required unfilled recorded in `unanswered`, once per job | unit/live | `test_unanswered_required_only_once_per_job` | Wave 0 |
| FILL-04 | Cap respected (cap=2 with 4 queued -> 2 `filling/ready/needs_input`, 2 `queued`); next starts when one applied/closed; cap read live from settings | live + db | `test_cap_and_refill`, `test_cap_setting_validation` | Wave 0 |
| FILL-04 | claim vs `undo` race: guarded UPDATE | unit (db) | `test_claim_is_atomic` | Wave 0 |
| FILL-05 | Fixture Submit click by the test (not the app) -> `applied`, red/amber answers saved via `save_answer`; company/300-char answers blocked; newest wins | live fixture | `test_submit_applied_and_captured` | Wave 0 |
| FILL-05 | Nothing auto-submitted: fixture server POST count == 0 until the test clicks; form whose own submit button reads "Apply" untouched | live fixture | `test_never_clicks_submit` | Wave 0 |
| FILL-05 | Listing "Apply" link click by person is not `applied`; invalid-required Submit not `applied`; script `dispatchEvent(new Event("submit"))` ignored | live fixture | `test_false_submit_detection` | Wave 0 |
| FILL-05 | Calling "Save my answers" / "Mark as applied" bar ops | live fixture | `test_bar_ops` | Wave 0 |
| FILL-06 | linkedin/indeed/reed/cv-library/totaljobs URLs + sources -> `needs_input` "Job board: copy answers from the panel", no scan/fill, counts toward cap; `core.is_board` table test | unit + live (fixture served as a board via host override or source field) | `test_is_board`, `test_board_slot_not_filled` | Wave 0 |
| D-03/D-27 | tab closed -> `queued`; whole window closed -> all `queued`, context relaunched; start-up reset leaves applied/skipped | live + db | `test_tab_close_requeues`, `test_startup_reset` | Wave 0 |
| D-06..D-10 | Apply click opens popup -> adopted; multi-page fill; login wall reason then refill; no-form after 30 s (patch timeout to 1 s); iframe field filled | live fixture | `test_apply_popup`, `test_multipage`, `test_login_wall`, `test_no_form_timeout`, `test_iframe` | Wave 0 |
| D-17 | no CV -> red + reason; CV present -> `set_input_files` | live fixture | `test_cv_missing_and_present` | Wave 0 |
| Security | non-http job URL not navigated; password field never filled/captured; binding returns None for untracked page | unit + live | `test_url_guard`, `test_password_ignored`, `test_untracked_page_no_state` | Wave 0 |

### Sampling Rate
- **Per task commit:** `cd api && ../.venv/bin/python test_autofill.py` (unit tests first in file; live ones skip without a browser)
- **Per wave merge:** full suite command above
- **Phase gate:** full suite green, then the end-of-phase human check (`human_verify_mode: end-of-phase`): headed run on the real machine with Form A/B open in the visible window, person types a missing answer and clicks Submit, confirms `applied` and a saved answer; one real ATS page with Chrome and later Edge on the Windows PC

### Wave 0 Gaps
- [ ] `api/test_autofill.py` - covers everything above
- [ ] `api/tests/form_a.html` - name/email/phone/CV file, required visa-sponsorship select, no cover-letter field
- [ ] `api/tests/form_b.html` - differently worded visa question (fuzzy -> amber), cover-letter textarea, optional unfilled field
- [ ] small extra fixtures: listing page with Apply link (same tab and `target=_blank`), 2-page form, iframe-embedded form, login-wall page, form with `<button type=submit>Apply</button>`, form with a required empty field
- [ ] Fixture server with POST counter (copy the `Handler`/`serve` pattern from `test_details.py`)
- [ ] No framework install needed

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (local single-user; the app never handles site passwords) | password inputs excluded from scan, fill and capture |
| V3 Session Management | no (site sessions live only in the dedicated browser profile) | profile dir under gitignored `api/data/` |
| V4 Access Control | no new routes | existing `local_only` guard unchanged |
| V5 Input Validation | yes | `core.http_url` on job URL before `goto`; page-derived labels/values are untrusted: length-capped, type-checked in binding handler, never interpolated into JS/selectors, stored via `save_answer` (parameterised SQL) |
| V6 Cryptography | no | none added; keyring untouched |
| V12 Files | yes (light) | CV path from `db.cv_file_name()` only (fixed name, never from the page or client) |
| V13 API | minimal | one setting key added (`autofill_tabs`) validated in `_clean`; no new endpoints required |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Hostile page calls the binding to forge `applied`/save answers or read the panel | Spoofing / Info disclosure | Random per-process binding name; `isTrusted` only; `state` None for untracked pages; panel only to top-frame board slots; validate payloads |
| Job URL is `file:`/localhost/LAN (poisoned alert email) | Elevation / SSRF-like | `core.http_url` gate before any navigation (no `fetchable`: it would also block boards) |
| Selector/JS injection through label text | Tampering | `data-jh` index tagging; `evaluate(fn, arg)` only |
| Auto-submit by our own click | Tampering (project rule) | Apply allow/deny lists, never `type=submit`/inside `<form>`, only when no form present, POST-count test |
| PII leakage to third-party iframes on the page | Info disclosure | Panel/profile data never injected into page DOM except in the closed-shadow bar of a board top frame; fills use Playwright (no PII in page script) |
| Answer poisoning (hostile page sets a saved answer) | Tampering | `save_answer` caps (300 chars, no company); answers editable/deletable on Profile page; `ponytail:` note |
| Captured sensitive data (passwords, card fields) | Info disclosure | Never capture `password`, `file`, hidden; only fields the app itself outlined red/amber |

## Sources

### Primary (HIGH confidence)
- Repository files read this session: `api/browser.py`, `api/db.py`, `api/app.py`, `api/core.py` (lines 40-100, 336-364, 414-453, 550-572), `api/watcher.py`, `api/requirements.txt`, `api/test_details.py` (head/tail), `.gitignore`, `PLAN.md` (Apply queue, Known limits, Verification), `05-CONTEXT.md`, `REQUIREMENTS.md`, `STATE.md`
- Experiments run this session in the scratchpad against the project's `.venv` (Playwright 1.60.0, Chrome on macOS, headed and headless persistent contexts): event pumping (`time.sleep` vs `wait_for_timeout`), context-wide `expose_binding` incl. return values, `source["page"]`/`source["frame"]`, popups via `ctx.on("page")` + `opener()`, page/context close order, cross-origin iframe `data-jh` tagging + `fill`/`select_option`/`set_input_files`, closed shadow root + `adoptedStyleSheets` + `el.style` under a strict-CSP page, and the binding-callback deadlock
- https://playwright.dev/python/docs/api/class-browsertype (`launch_persistent_context`), https://playwright.dev/python/docs/api/class-browsercontext (`expose_binding`, `add_init_script`, `on("page")`) - API surface cross-checked against the experiments

### Secondary (MEDIUM confidence)
- Web search on sync-API event dispatch (greenlet dispatcher fiber; Java issue showing the same `waitForTimeout` pump pattern) - consistent with the experiments, which are the authority

### Tertiary (LOW confidence)
- Chromium session-cookie, clipboard secure-context and Edge parity points (A1, A3, A4) - training knowledge, flagged for the human check

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - no new packages; Playwright already pinned and installed
- Architecture (thread model, bindings, tab lifecycle): HIGH - each mechanism reproduced on this machine
- Label/required/Apply-button heuristics: MEDIUM - correct for our fixtures; real ATS variety will push some jobs to `needs_input` (accepted by D-12/D-14)
- Pitfalls: HIGH for 1-3, MEDIUM for 4-9

**Research date:** 2026-11-20
**Valid until:** 2026-12-20 (Playwright pinned `<1.61`; stable)
