# Phase 6: Apply Queue API - Research

**Researched:** 2026-11-21
**Domain:** Flask + sqlite3 queue endpoints on top of a single-thread Playwright autofill worker (Python 3.9, React 19 page)
**Confidence:** HIGH for the in-repo design (every file below was read this session); MEDIUM for OS-level window focus (D-05), which needs a human check

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**When tabs open (supersedes Phase 5 D-03, D-04 in part, D-24 last clause, D-26 last sentence, D-27)**
- **D-01:** Queueing a job from the Jobs page opens its tab straight away (the person's choice).
- **D-02:** A job whose tab is closed before Submit (tab or whole window) does NOT reopen. It stays in the queue as "Waiting" until the person clicks Continue applying. No cooldown is needed any more.
- **D-03:** On app start, jobs left as `filling` / `ready` / `needs_input` become "Waiting" and do NOT reopen. Reversibility: reversible, start-up behaviour only.
- **D-04:** Autofill never opens a tab except for D-01 and D-05. In particular, freeing a tab (applied, closed, skipped) does not start the next queued job.
- **D-05:** "Continue applying" opens that job's tab. If its tab is already open, bring that tab to the front instead of opening a second one.

**Tab limit**
- **D-06:** If the tab limit (autofill_tabs, default 5) is full when a job is queued, the job waits in the queue as "Waiting" for a click. It does not open later by itself.
- **D-07:** A Continue applying click always opens the job, even past the limit. The limit only governs D-01 openings.

**Apply queue page**
- **D-08:** Two groups: "Open now" first (jobs with an open tab, each with its status/reason, e.g. "Ready to submit", "Needs your input: Do you require visa sponsorship?", "Job board: copy answers from the panel"), then "Waiting" (no tab).
- **D-09:** Row buttons: Continue applying, Skip, Mark as applied. No "open listing in normal browser" button.
- **D-10:** The page polls every few seconds (reuse the existing `usePoll` pattern) so statuses and removals show without a reload.
- **D-11:** Applied and skipped jobs leave the page. Applied history belongs to the later Dashboard page.

**Unanswered questions**
- **D-12:** A "Questions to answer" box at the top of the Apply queue page, most-asked first (QUEUE-02).
- **D-13:** Answering saves the answer for all future forms (existing answers store and matching) AND types it into every open tab that asks that question (QUEUE-03). Waiting jobs use it when continued.
- **D-14:** If the form offered choices (dropdown, radio, Yes/No), the box offers the same choices; otherwise a text box. This needs the options recorded alongside the unanswered question.

**Skip**
- **D-15:** Skip on a job with an open tab closes the tab and drops the job from the queue (status `skipped`).
- **D-16:** Undo is a short "Skipped. Undo" toast right after, like the Jobs page's dismiss undo. No skipped list.

### Claude's Discretion
- API shape for the new actions (e.g. `POST /api/queue/<id>/open`, skip and applied endpoints), how "open" vs "waiting" is derived (live slot membership vs a stored flag), and how an answer is pushed into open tabs on the browser thread.
- Exact wording, empty states, and layout details, following the existing pages.
- Whether `waiting` is a new status value or `queued` simply means waiting; keep the change to `db.STATUSES` minimal and consistent with the weekly stats that read `status_changed_at`.

### Deferred Ideas (OUT OF SCOPE)
- Applied history / progress list: Dashboard page (later).
- "Open the listing in my normal browser" button: not wanted now.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| QUEUE-01 | `GET /api/queue` lists queued jobs with status, and the queue survives restarts | `db.list_queue` over `QUEUE_STATUSES`; `queued` is Waiting, so the DB alone is the truth and `reset_fill` already makes a restart safe (Architecture, Pattern 1) |
| QUEUE-02 | The API lists unique unanswered questions across the queue, ordered by how often they were seen | `GET /api/questions`; `options` column plus `unanswered_jobs` link table; read-time filter (Pattern 4) |
| QUEUE-03 | Answering a question saves it and fills it in every open form that asks it | Reuse `POST /api/answers` (`save_answer`) then `autofill.replan()`; the existing `_fill_pass` does the typing (Pattern 5) |
| QUEUE-04 | A job can be skipped to drop it from the queue | `skip` transition; the existing `_reap` already closes the tab of a job that is no longer in `FILL_STATUSES` (Pattern 6) |
</phase_requirements>

## Summary

The phase is mostly **deleting automatic behaviour** from `autofill.py` and exposing the existing DB state. The worker currently claims the best queued job on every tick (`_start`), requeues closed tabs onto a 10-minute in-memory cooldown, and reopens everything after a restart. The new rule is "a tab opens only when a request names that job" (D-01 queue click, D-05 Continue click). That removes `_start`, `claim_next`, `next_queued_id`, `_cooling`, `COOLDOWN` and `REQUEUE_COOLDOWN_SECONDS`, and replaces them with a small in-memory request list that the tick drains.

No new job status is needed. `queued` already means "no tab" (`_requeue`, `_unclaim` and `reset_fill` all write it) and `filling` / `ready` / `needs_input` already mean "a tab is open" (set only after a claim, cleared by `_reap`). So `open = status != 'queued'` is derived from the database alone and never reads `slots` from the Flask thread. `db.STATUSES` and the weekly `stats()` stay unchanged; only `TRANSITIONS` gains `skip` and `applied`, and `undo` learns that a skipped job goes back to `queued`.

The two risky parts are (1) answering a question must reach tabs that are driven by the browser thread, which the existing `slot.sig = None` re-plan trick solves without touching Playwright from Flask, and (2) the `unanswered` table has no link to jobs, so `times_seen` inflates every time a closed job is continued and finished jobs' questions never leave the box. A tiny `unanswered_jobs` link table fixes both. Bringing a tab to the front is a Playwright call that only activates the tab; raising the OS window is not guaranteed and needs a human check on Windows.

**Primary recommendation:** Keep `queued` = Waiting. Add `REQUESTS` (a deque of job ids) drained by `tick` for D-01 and a synchronous `browser.submit(open_job)` for D-05, with one shared `_open_job`. Add `options` plus an `unanswered_jobs` link table in `db.py`. Reuse `POST /api/answers` and call `autofill.replan()` after it. Add `skip` and `applied` to `TRANSITIONS`. Serve `GET /api/queue` and `GET /api/questions` as two lists.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Queue listing and survive-restart (QUEUE-01) | API / Backend (`db.list_queue`) | Database / Storage | State is the jobs table; no in-memory source of truth |
| Open vs Waiting | Database / Storage (status) | API / Backend | Derived from status so the Flask thread never reads browser-thread state |
| Opening / fronting / closing tabs | Browser thread (`autofill.py`, via `browser.submit`) | API / Backend (requests it) | Playwright sync API is not thread-safe; only the browser thread touches `page` |
| Unanswered questions with options (QUEUE-02) | Database / Storage | API / Backend | Recorded by the fill pass on the browser thread, read by Flask |
| Answer saved and pushed into open tabs (QUEUE-03) | API / Backend (`save_answer`) | Browser thread (re-plan on next tick) | Saving is a DB write; typing is a Playwright action |
| Skip / Mark as applied (QUEUE-04) | API / Backend (status write) | Browser thread (`_reap` closes or drops the tab) | The tick already reacts to status changes made elsewhere |
| Apply queue page, drafts, toast | Browser / Client (React) | API / Backend | UI-SPEC is binding; polling is the only sync mechanism |

## Standard Stack

No new packages. Everything below is already installed and pinned in the repo. [VERIFIED: api/requirements.txt, ui/package.json read this session]

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Flask | >=3.0 | New routes `/api/queue`, `/api/questions`, `/api/jobs/<id>/open|skip|applied` | Already the only server (`api/app.py`) |
| stdlib `sqlite3` | Python 3.9.6 | Link table, `options` column, queue queries | Project constraint: no ORM |
| Playwright (Python) | 1.60.0 installed, pinned `>=1.49,<1.61` | `page.bring_to_front()`, `ctx.new_page()` on the browser thread | Already the autofill engine |
| React | ^19.2.8 | Queue page using existing `usePoll`, `request`, `UndoToast` | UI-SPEC: no new dependency |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `open = status != 'queued'` | Live `id in autofill.slots` read from Flask | Cross-thread read of browser-thread state; goes stale for up to a tick; still needs the DB status for restart. Rejected |
| `open` stored flag column | New column | A second source of truth that can disagree with status. Rejected |
| New `waiting` status | `db.STATUSES` + `TRANSITIONS` + stats change | Not needed: `queued` already means waiting. Rejected |
| One payload `GET /api/queue` returning `{jobs, questions}` | Two lists | UI-SPEC "partial" rows assume two independent polls; QUEUE-01 says the endpoint "lists queued jobs". Use two endpoints |
| `browser.submit(open_job)` for D-01 (fire and forget) | `REQUESTS` drained by `tick` | Fire-and-forget opens tabs the moment a test or route queues a job, which breaks tests that queue without wanting a tab and removes the "tests drive `tick` by hand" control. Use `REQUESTS` for D-01 |

**Installation:** none.

**Version verification:** `.venv/bin/pip list` shows `playwright 1.60.0`; `ui/package.json` pins `react ^19.2.8`, `motion 14.14.0`. No `npm view` / `pip index` run because nothing is installed. [VERIFIED: pip list, package.json]

## Package Legitimacy Audit

No external packages are installed by this phase (UI-SPEC "No new ... dependency"), so the `package-legitimacy` gate does not apply.

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 Jobs page "Add to queue"                     Apply queue page (/queue, polls 5 s)
        |                                       |  GET /api/queue      -> rows (status, reason, open)
        v                                       |  GET /api/questions  -> {question, times_seen, options}
 POST /api/jobs/<id>/queue                      |  POST /api/jobs/<id>/open | skip | applied | undo
   db.set_status(queue)                         |  POST /api/answers  (then autofill.replan())
   autofill.request_open(id) --D-01--+          |
        (dropped if sign-in open)    |          v
                                     |     Flask thread (never touches a Page)
                                     |          |
                    REQUESTS deque <-+          +--- Continue: browser.submit(open_job).result(60 s)
                          |                     |                    |
                          v                     |                    v
   autofill thread: _loop -> _drain -> browser.submit(tick)      browser thread (the ONLY Playwright caller)
                                                  |
   tick: _flush -> _lost_context -> _unclaim -> [sign-in pause] -> take REQUESTS
         -> open window only if a request exists -> pump -> _reap -> _open_wanted (cap, D-06) -> _step each slot
                                                  |
   open_job (D-05/D-07): _flush -> _lost_context -> open window if none -> _open_job(force: ignore cap)
                                                  |
   _open_job: slot already open -> page.bring_to_front()
              else db.claim_job (guarded UPDATE) -> _open_slot (goto) -> slot filled by later ticks
                                                  |
   _step/_fill_pass: fills empty fields, db.record_unanswered(question, options, job_id), sets ready / needs_input
   _reap: tab closed by person -> _requeue (status queued, NO cooldown)  |  status skipped/undone -> _close tab
                                    status applied -> _drop slot, tab stays open (D-24)
                                                  |
                                            SQLite (jobs, answers, unanswered, unanswered_jobs)
```

### Recommended Project Structure
```
api/
├── db.py            # QUEUE_STATUSES, claim_job, list_queue, queue_row, list_unanswered, record_unanswered(options, job_id), TRANSITIONS (+skip, applied)
├── autofill.py      # REQUESTS, request_open, _open_wanted, _open_job, open_job, replan; delete _start/_cooling/COOLDOWN
├── app.py           # GET /api/queue, GET /api/questions, POST /api/jobs/<id>/open; skip+applied join job_action; answers call replan
├── test_api.py      # queue/questions/transition/answer tests (no browser)
├── test_autofill.py # rewrite tests that encode cooldown / auto-start; add live open/continue/skip/answer tests
└── test_ui_smoke.py # queue page tests
ui/src/
├── pages/Queue.tsx, components/QuestionsBox.tsx, components/QueueRow.tsx   # per 06-UI-SPEC component inventory
├── lib/queue.ts + queue.test.ts                                           # pure functions, node --test
└── api.ts, App.tsx                                                         # QueueJob / Question types; replace the /queue Placeholder
```

### Pattern 1: Waiting = `queued`, open = any fill status (no new status)

**What:** `open` is `status != 'queued'`. Every code path that ends a tab already writes `queued`: `_requeue`, `_unclaim`, `reset_fill`.
**Verbatim quotes:**
- `db.py:295` `STATUSES = ("new", "dismissed", "queued", "filling", "ready", "needs_input", "applied", "skipped")` [VERIFIED: api/db.py:295]
- `db.py:319` `FILL_STATUSES = ("filling", "ready", "needs_input")` [VERIFIED: api/db.py:319]
- `db.py:296-300` `TRANSITIONS = {"dismiss": (("new",), "dismissed"), "queue": (("new",), "queued"), "undo": (("dismissed", "queued"), "new"),}` [VERIFIED: api/db.py:296-300]

```python
# db.py: define before TRANSITIONS (FILL_STATUSES currently sits below it, so move the pair up)
FILL_STATUSES = ("filling", "ready", "needs_input")
QUEUE_STATUSES = ("queued",) + FILL_STATUSES  # what the Apply queue page lists

TRANSITIONS = {
    "dismiss": (("new",), "dismissed"),
    "queue": (("new",), "queued"),
    "undo": (("dismissed", "queued"), "new"),
    "skip": (QUEUE_STATUSES, "skipped"),       # D-15
    "applied": (QUEUE_STATUSES, "applied"),    # Mark as applied; also allowed from Waiting (the person applied elsewhere)
}

def list_queue(conn) -> List[dict]:
    marks = ",".join("?" * len(QUEUE_STATUSES))
    rows = conn.execute("SELECT id, title, company, location, status, fill_reason FROM jobs WHERE status IN (%s)"
                        " ORDER BY status_changed_at, id" % marks, QUEUE_STATUSES)  # oldest queued first; claim keeps status_changed_at
    return [{"id": r["id"], "title": r["title"], "company": r["company"], "location": r["location"],
             "status": r["status"], "reason": r["fill_reason"], "open": r["status"] != "queued"} for r in rows]
```
`set_status` must special-case undo of a skipped job (UI-SPEC: "the job reappears in Waiting"):
```python
# inside set_status, after reading allowed/to from TRANSITIONS and before the guarded UPDATE
cur_status = conn.execute("SELECT status FROM jobs WHERE id = ?", (job_id,)).fetchone()
if action == "undo" and cur_status and cur_status["status"] == "skipped":
    allowed, to = ("skipped",), "queued"
```
The guarded `UPDATE ... AND status IN (...)` keeps it race-safe. `set_status` writes `status_changed_at = datetime('now')`, which is correct for `applied` and `skipped`; `stats()` only counts `queued`, `dismissed`, `applied`, so it needs no change.

**Why no change to `reset_fill` (D-03):** it already sets `queued` for the three fill statuses and keeps `status_changed_at`. D-03 is satisfied because nothing claims `queued` jobs any more. Update its docstring and `autofill.start()` comment from D-27 to D-03 only.

### Pattern 2: Requests, not scanning (D-01, D-04, D-06)

**What:** The tick no longer asks the DB "what is queued?". It drains an in-memory list of ids that the queue route put there.

```python
# autofill.py
REQUESTS = collections.deque()  # job ids the queue route asked to open (D-01); drained by the tick, lost on restart (the job stays Waiting)

def request_open(job_id):
    """Flask thread: a freshly queued job asks for its tab. Dropped while the sign-in window is open (D-04: nothing opens later by itself)."""
    if not browser.signin_open():
        REQUESTS.append(job_id)
    WAKE.set()

def _take_requests():
    ids = []
    while REQUESTS:
        ids.append(REQUESTS.popleft())
    return ids

def _busy():
    if browser.signin_open():
        return False
    return bool(slots or _UNCLAIM or REQUESTS)   # no DB read: a queued job alone never keeps the loop awake
```
`tick` changes (everything else stays):
```python
def tick(pw):
    global ctx
    conn = db.connect()
    try:
        _flush(conn); _lost_context(conn); _unclaim(conn)
        wanted = _take_requests()                  # before the pause check: a paused tick drops them (job stays Waiting)
        if browser.signin_open():
            return
        if ctx is None:
            if not wanted:
                return                              # idle: no window, Playwright untouched (test_idle_never_starts_browser)
            ctx = _open_context(pw)                 # BrowserUnavailable: requests already taken, jobs stay queued
        ...pump, _flush, _lost_context, _reap unchanged...
        _open_wanted(conn, wanted)                  # replaces _start(conn)
        ...step loop unchanged...
```
```python
def _open_wanted(conn, ids):
    cap = db.get_settings(conn)["autofill_tabs"]   # read every tick, so a settings change applies live
    for job_id in ids:
        if len(slots) >= cap:
            break                                   # D-06: the rest stay Waiting and are never retried
        _open_job(conn, job_id)
```

### Pattern 3: Continue applying (D-05, D-07) = one synchronous browser-thread call

Mirror `google_signin_post` (app.py:332-344), which already waits on `browser.submit(...)` with `RESULT_TIMEOUT_SECONDS` and maps `BrowserUnavailable` to 503. [VERIFIED: api/app.py:332-344]

```python
# autofill.py
def _open_job(conn, job_id):
    """True when the job has an open tab afterwards. The one place a tab is opened (D-04)."""
    slot = slots.get(job_id)
    if slot is not None:
        try:
            slot.page.bring_to_front()               # D-05: Playwright's own words are "Brings page to front (activates tab)"
            return True
        except Error:
            _requeue(conn, slot)                     # stale handle: the person closed it a moment ago; fall through and reopen
    job = db.claim_job(conn, job_id)                 # guarded UPDATE; None when the job left the queue (undo, skip) meanwhile
    if job is None:
        return False
    try:
        _open_slot(conn, job)
    except Exception:
        log.exception("Could not open a tab for job %s", job["id"])
        s = slots.pop(job["id"], None)
        if s is not None:
            PAGES.pop(s.page, None)
            try:
                s.page.close()
            except Error:
                pass
        _UNCLAIM.add(job["id"])                      # same write-back as today, minus COOLDOWN
        _unclaim(conn)
        return False
    return job_id in slots

def open_job(pw, job_id):
    """Browser thread: Continue applying. Fronts the open tab or opens one, even past the tab limit (D-07)."""
    global ctx
    if browser.signin_open():
        raise browser.BrowserUnavailable("Finish signing in to Google first: close the sign-in window, then try again")
    with closing(db.connect()) as conn:
        _flush(conn)
        _lost_context(conn)
        if ctx is None:
            ctx = _open_context(pw)
        _open_job(conn, job_id)
    WAKE.set()                                       # slots is non-empty now: the loop ticks and the form gets filled
```
```python
# db.py
def claim_job(conn, job_id) -> Optional[dict]:
    """queued (or a fill status left with no tab, e.g. a bad link) becomes filling in one guarded UPDATE; None if the job left the queue."""
    with conn:
        cur = conn.execute("UPDATE jobs SET status = 'filling', fill_reason = '' WHERE id = ? AND status IN (%s)"
                           % ",".join("?" * len(QUEUE_STATUSES)), (job_id,) + QUEUE_STATUSES)
    return get_job(conn, job_id) if cur.rowcount == 1 else None
```
```python
# app.py
@app.post("/api/jobs/<int:job_id>/open")
def job_open(job_id):
    conn = get_db()
    row = conn.execute("SELECT status FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None:
        return jsonify(error="Job not found"), 404
    if row["status"] not in db.QUEUE_STATUSES:
        return jsonify(error="Cannot open a job that is %s" % row["status"]), 409
    fut = browser.submit(lambda pw: autofill.open_job(pw, job_id))
    try:
        fut.result(timeout=browser.RESULT_TIMEOUT_SECONDS)
    except browser.BrowserUnavailable as e:
        return jsonify(error=str(e)), 503
    except concurrent.futures.TimeoutError:
        fut.cancel()
        return jsonify(error="The job browser is busy. Try again in a minute."), 503
    rows = [r for r in db.list_queue(conn) if r["id"] == job_id]
    if not rows or rows[0]["status"] == "queued":    # the tab could not open
        return jsonify(error="Could not open this job. Try again."), 502
    return jsonify(rows[0])
```
`open_job` and `tick` both run on the browser thread's FIFO queue, so a Continue waits behind at most one tick and the two never interleave.

### Pattern 4: Unanswered questions with options (D-14, QUEUE-02)

`unanswered` today: [VERIFIED: api/db.py:51-56]
```
CREATE TABLE IF NOT EXISTS unanswered (
  id INTEGER PRIMARY KEY,
  question TEXT NOT NULL UNIQUE,
  times_seen INTEGER NOT NULL DEFAULT 1,
  last_seen TEXT NOT NULL DEFAULT (datetime('now'))
);
```
`question` is the **normalised** label (`core.normalise`: lower case, runs of non-word characters become one space, `core.py:14-15`) [VERIFIED: api/core.py:14-15]. The UI shows it capitalised (UI-SPEC) and must send back exactly the API string; `save_answer` normalises again (idempotent) and deletes the matching `unanswered` row (db.py:432). [VERIFIED: api/db.py:432]

**Schema change with no migration framework** = the existing guarded `ALTER` pattern in `init_db` (db.py:79-87), plus one `CREATE TABLE IF NOT EXISTS` in `SCHEMA`:
```python
# SCHEMA addition
CREATE TABLE IF NOT EXISTS unanswered_jobs (
  question TEXT NOT NULL,
  job_id INTEGER NOT NULL,
  PRIMARY KEY (question, job_id)
);
# init_db addition, same shape as the fill_reason block
if "options" not in [r[1] for r in conn.execute("PRAGMA table_info(unanswered)")]:
    with conn:
        conn.execute("ALTER TABLE unanswered ADD COLUMN options TEXT")   # JSON list of strings, NULL = a free-text field
```
```python
MAX_OPTIONS, MAX_OPTION_CHARS = 100, 200   # page data is untrusted; more than this falls back to a text box

def record_unanswered(conn, question, options=None, job_id=None) -> None:
    q = core.normalise(question)[:core.MAX_QUESTION_CHARS]
    if not q:
        return
    opts = None
    if (isinstance(options, list) and 0 < len(options) <= MAX_OPTIONS
            and all(isinstance(o, str) and 0 < len(o) <= MAX_OPTION_CHARS for o in options)):
        opts = json.dumps(options)
    with conn:
        new = job_id is not None and conn.execute(
            "INSERT OR IGNORE INTO unanswered_jobs (question, job_id) VALUES (?, ?)", (q, job_id)).rowcount == 1
        conn.execute("INSERT INTO unanswered (question, options) VALUES (?, ?) ON CONFLICT(question) DO UPDATE SET"
                     " options = COALESCE(excluded.options, unanswered.options), last_seen = datetime('now')"
                     + (", times_seen = times_seen + 1" if new or job_id is None else ""), (q, opts))
```
Call site (autofill.py:576-578): `db.record_unanswered(conn, q, d["options"], slot.job["id"])`. The per-slot `slot.counted` set stays (it avoids a write per pass).

```python
def list_unanswered(conn) -> List[dict]:
    marks = ",".join("?" * len(QUEUE_STATUSES))
    rows = conn.execute(
        "SELECT u.question, u.options, COUNT(*) AS times_seen FROM unanswered u"
        " JOIN unanswered_jobs l ON l.question = u.question"
        " JOIN jobs j ON j.id = l.job_id AND j.status IN (%s)"
        " GROUP BY u.question ORDER BY times_seen DESC, u.last_seen DESC, u.question" % marks, QUEUE_STATUSES).fetchall()
    answers = list_answers(conn)
    out = []
    for r in rows:
        options = json.loads(r["options"]) if r["options"] else None
        if core.find_answer(r["question"], answers, options):   # a similar saved answer now covers it: do not ask twice
            continue
        out.append({"question": r["question"], "times_seen": r["times_seen"], "options": options})
    return out
```
This gives "unique questions across the queue" (a finished or skipped job's questions drop out), an honest "Asked on N applications" (distinct jobs, not re-opens), and options for radios/selects. `GET /api/questions` returns `jsonify(db.list_unanswered(get_db()))`.

Simpler fallback if the planner wants the smallest diff: skip the link table, add only `options`, and list the whole `unanswered` table by `times_seen DESC`. Ceiling: `times_seen` rises on every reopen (a new `Slot` has an empty `counted` set) and skipped jobs' questions never leave. Not recommended, because D-02 makes reopening a normal action.

### Pattern 5: Answer saved, then every open tab re-planned (D-13, QUEUE-03)

Reuse `POST /api/answers` (app.py:215-225): it calls `db.save_answer(..., "profile", ...)`, enforces the 300-character and company rules, returns 400 `{"error": "Not saved: ..."}`, and deletes the `unanswered` row. [VERIFIED: api/app.py:215-225, api/db.py:418-434] Add one line after a successful save in `answers_post` and `answers_put`:
```python
autofill.replan()
```
```python
# autofill.py
def replan():
    """Flask thread: a saved answer may fill fields that open tabs left red. Only plain attributes are written; the next _step
    sees a changed signature and runs _fill_pass, which fills empty fields from the answers it reads then (D-11 and cleared fields are kept)."""
    for slot in list(slots.values()):
        slot.sig, slot.next_sig_at = None, 0.0
    WAKE.set()
```
Ordering is safe because Flask commits the answer **before** resetting `sig` (a pass that began earlier either re-runs or already read the new row). Waiting jobs need nothing: they read `list_answers` when opened. The existing `_fill_pass` already marks the status `ready` or `needs_input` and updates the row reason, so the page sees the result on its next poll (the UI refetches after saving, per UI-SPEC).

### Pattern 6: Skip and Mark as applied are status writes

`_reap` already handles both (autofill.py:227-233): `status == "applied"` -> `_drop(slot)` with the tab left open (D-24), `status not in db.FILL_STATUSES` -> `_close(slot)`. `test_external_skip_closes_tab` proves the skip path today. [VERIFIED: api/autofill.py:226-233, api/test_autofill.py:678-697]

```python
# app.py: extend the existing route; skip and applied return the updated job like dismiss/queue
@app.post("/api/jobs/<int:job_id>/<any(dismiss, queue, undo, skip, applied):action>")
def job_action(job_id, action):
    try:
        job = db.set_status(get_db(), job_id, action)
        if action == "queue":
            autofill.request_open(job_id)       # was autofill.WAKE.set()
        return jsonify(job)
    ...unchanged...
```
- A skip written by the API closes the tab on the next tick (<= a few hundred ms while any slot exists).
- Marking applied through the API does **not** run `_capture` (answers typed in the tab are not saved); the in-tab bar's Mark as applied does. Accept and document (`# ponytail:`). If the person hit Submit in the tab at the same moment, `_flush` still captures through `slot.submitted`.
- `applied` is allowed from Waiting too, because the UI shows the button on every row.

### Pattern 7: D-02 (closed tab stays Waiting)

Delete `COOLDOWN`, `_cooling()`, `REQUEUE_COOLDOWN_SECONDS`, the `COOLDOWN[...]` line in `_requeue`, in `_start`'s failure branch, and the `COOLDOWN.pop` loop in `start_signin` (autofill.py:51, 61, 166, 182-187, 197, 253). [VERIFIED: api/autofill.py:51,61,166,182-187,197,253] `_requeue` becomes `db.fill_set(conn, id, "queued"); _drop(slot)`. `_lost_context` already requeues every unfinished slot (window closed) and clears `ctx`; with `tick` returning early when `ctx is None and not wanted`, the window is not relaunched until a request names a job. Delete `_start` and `db.claim_next` / `db.next_queued_id` (or keep `next_queued_id` only if a test still needs it; production no longer calls it).

### Anti-Patterns to Avoid
- **Calling `page.*` or `ctx.*` from a Flask route.** Only `browser.submit(...)`. `replan()` is allowed because it writes two plain attributes (the tick already does `slot.sig = None` on failure).
- **Reading `autofill.slots` to compute `open`.** Use status.
- **A route that opens a tab fire-and-forget for D-01.** Use `REQUESTS`; tests then keep control of when a tab opens.
- **Retrying a dropped request.** D-06 and D-04 say a full or paused queue leaves the job Waiting for a click.
- **Adding a `waiting` status.** It touches `STATUSES`, `set_status`, the jobs list filter and `stats()` for nothing.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Typing a saved answer into open forms | A second filler | `_fill_pass` via `replan()` | It already respects empty-only (D-11), cleared fields, amber/red, option mapping, and sets `ready` |
| Saving an answer with the company/length rules | New validation | `db.save_answer` through `POST /api/answers` | D-12 save-blocking rule and `unanswered` cleanup already live there |
| Closing a skipped job's tab | A close call in the skip route | `_reap` status check | Already tested (`test_external_skip_closes_tab`) and thread-safe |
| Cross-thread "open this job" | A new queue or lock | `collections.deque` (`REQUESTS`) and `browser.submit` | One consumer; the browser thread already serialises everything |
| Optimistic leave, rollback, Undo toast | A second toast | `useJobActions` pattern and `UndoToast` | UI-SPEC says reuse |
| Polling | A websocket or SSE | `usePoll('/api/queue', 5000)` | `usePoll` already pauses when hidden and keeps last data on error |

**Key insight:** every behaviour the phase needs already exists as a reaction to a status change or a stale `sig`; the work is to expose those triggers through routes and to stop the worker starting jobs itself.

## Runtime State Inventory

This is a behaviour change plus a small schema addition, not a rename. Checked explicitly:

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | `jobs` rows in `queued` / `filling` / `ready` / `needs_input` left from earlier runs; `unanswered` rows recorded before this phase have no `options` and no `unanswered_jobs` links | `init_db` guarded ALTER adds `options` (NULL = text box). Legacy `unanswered` rows have no links, so they do not show in the box; they reappear (with options) the next time a form asks. Acceptable, there is no end-user data yet [ASSUMED] |
| Live service config | None. Verified: no external service holds job-status strings | None |
| OS-registered state | The autofill Edge/Chrome window is a separate process on `api/data/browser-profile` and survives an app restart. It still holds the previous run's tabs (untracked: the in-tab bar's binding answers null for them). After restart those jobs are Waiting and **Continue opens a second tab**; the old tab lingers | Document as a ponytail ceiling; do not try to adopt old tabs. Mention in the human check |
| Secrets/env vars | None. Verified: no new key; `JOBHELPER_DB` unchanged | None |
| Build artifacts | `api/static/` is the built UI (generated, not committed); `test_ui_smoke.py` serves it | Run `npm --prefix ui run build` before the smoke test |

## Common Pitfalls

### Pitfall 1: Tests that encode the old behaviour
**What goes wrong:** the executor changes `autofill.py`, then 8-10 tests fail for reasons that are the intended change.
**Why it happens:** the live tests rely on the cooldown (`_cooling`, `COOLDOWN`, `REQUEUE_COOLDOWN_SECONDS`) and on auto-start after a slot frees. [VERIFIED: grep of api/test_autofill.py lines 191, 417-422, 530-531, 552, 615, 668, 810, 827, 1773, 1827, 1831]
**How to avoid:** rewrite them in the same plan as the code change (map below). `reset_autofill` must also `autofill.REQUESTS.clear()` because job ids repeat across temp databases (it already clears `COOLDOWN` for the same reason). The `queue(client, ...)` helper keeps working: the route now calls `request_open`, and the test's `ticks()` call drains it, so most live tests need no edit.

| Test | Change |
|------|--------|
| `test_claim_order_and_atomic` | becomes `claim_job` tests: guarded, refuses new/dismissed/applied/skipped, loses a race to an undo |
| `test_cap_live` | queue 4 jobs with cap 2: exactly 2 open, 2 Waiting, none opens later; `open_job` on a third opens it past the cap |
| `test_tab_close_requeues` | close a tab: `queued`, no cooldown, **not reopened** after several ticks, other queued job not started (D-04) |
| `test_window_close_requeues_and_relaunches` | window closed: all `queued`, `ctx is None`, no relaunch until `open_job` |
| `test_external_skip_closes_tab` | tab closes, the next queued job does **not** start |
| `test_signin_pauses_autofill`, `test_google_signin_endpoint`, `test_browser_unavailable_keeps_queued`, `test_bad_url_not_opened`, `test_board_tab_close_requeues`, `test_board_popup_falls_back` | remove `_cooling` assertions; `_busy()` is now `bool(slots or _UNCLAIM or REQUESTS)` |
| `test_idle_never_starts_browser` | still must hold: no window and no Playwright call with no requests |
| `test_queue_wakes_autofill` | also assert `REQUESTS` holds the id after queue and not after a 409 |
| `SCHEDULER_CHILD`, `demo()` | the child posts `/queue` so it still works; `demo()` uses `db.set_status` directly, so call `autofill.request_open(job_id)` for each fixture job |

### Pitfall 2: A request for a job that left the queue
**What goes wrong:** the person swipes right then Undo before the tick runs, or skips it; the tick opens a tab anyway.
**How to avoid:** `claim_job` is a guarded UPDATE, so `rowcount == 0` returns `None` and nothing opens. Keep that guard; never open from a stale `job_id`.

### Pitfall 3: Dropped requests look like a bug
**What goes wrong:** cap full, window sign-in open, or Edge/Chrome missing means a queued job stays Waiting with no message.
**How to avoid:** that is the decision (D-06, D-04). The Waiting row says "Not open. Click Continue applying to open it." and Continue returns the real reason (503 "Edge or Chrome is not installed", or the sign-in message).

### Pitfall 4: `open` and the bad-link job
**What goes wrong:** `_open_slot` sets `needs_input` with `REASON_BAD_URL` and creates no slot (autofill.py:265-267), so the job is "open" by status with no tab; Continue re-claims it and ends up the same.
**How to avoid:** accept it: the row shows "Needs your input: Link is not a public web page" and Skip is the way out. `claim_job` allows `QUEUE_STATUSES` so Continue is not rejected. `open_job` returns without a tab, and the route still answers 200 with the row (the status is `needs_input`, not `queued`).

### Pitfall 5: Stale handle on Continue
**What goes wrong:** the person closed the tab a moment ago; Playwright has not delivered the close event, `slot.page.is_closed()` is still False, and `bring_to_front()` raises.
**How to avoid:** catch `Error` around `bring_to_front()` as in `_open_job`, `_requeue`, then open a fresh tab.

### Pitfall 6: Tab fronting only activates the tab
**What goes wrong:** Continue on an open job activates the tab inside the autofill window but the window stays behind the person's normal browser.
**Why:** Playwright's Chromium `bringToFront` sends only `Page.bringToFront` [VERIFIED: playwright 1.60.0 driver, `coreBundle.js`, `async bringToFront() { await this._mainFrameSession._client.send("Page.bringToFront"); }`]; Playwright docs say "Brings page to front (activates tab)." [CITED: playwright.dev/python/docs/api/class-page]; reports say the OS window is not necessarily raised. [CITED: web search, Playwright issues and the Mozilla CDP discussion]
**How to avoid:** do it as D-05 specifies and put it in the human check on Windows. Fallback if it does not raise the window: a CDP session `Target.getTargetInfo` then `Target.activateTarget` (ASSUMED to focus the window; untested). Do not add OS-specific code unless the human check fails.
**New tabs:** Playwright 1.60.0's `doCreateNewPage` sends `Target.createTarget` with only `url` and `browserContextId` (no `background`), so a new tab is requested in the foreground. [VERIFIED: playwright 1.60.0 driver coreBundle.js `doCreateNewPage`]

### Pitfall 7: Answering a question whose form option text differs
**What goes wrong:** the person picks "Yes" from the box; another open form offers "Yes, I do". `map_option` handles polarity (`core.py:430-451` `_polarity`, `map_option`) but a miss leaves a red field while the question has already left the box. [VERIFIED: api/core.py:430-451]
**How to avoid:** exact option text is offered (D-14), and `GET /api/questions` filters by `find_answer`; do not add retry logic. Cleared fields (`slot.cleared`) are never refilled by design.

### Pitfall 8: `unanswered.question` must round-trip exactly
The key is the normalised string. Send it back unchanged as `question` in `POST /api/answers`. Never title-case it before posting; the UI capitalises for display only.

### Pitfall 9: A flaky baseline test
One full-suite run of `test_autofill.py` stopped at `test_no_fields_stays_filling` (assertion at line 1148) and left a temp-profile Chrome running; a clean rerun passed all 59 (87.8 s). Treat that test as occasionally timing-sensitive, rerun before blaming the change, and kill only temp-profile Chrome (`--user-data-dir=/var/folders/...`), never the one on `api/data/browser-profile`.

## Code Examples

### replan test shape (unit, no browser)
```python
# a fake slot is enough: replan only writes attributes
slot = autofill.Slot({"id": 1}, FakePage()); slot.sig = "x"; slot.next_sig_at = 99.0
autofill.slots[1] = slot
autofill.replan()
assert slot.sig is None and slot.next_sig_at == 0.0
```

### Live answer-fills-open-form test shape
```python
fresh(); seed_applicant_without_visa()                 # Form A has the visa question, no saved answer
queue(c, job_id); ticks(lambda: statuses()[job_id] == "needs_input")
q = c.get("/api/questions").get_json()[0]
assert q["question"] == "do you require visa sponsorship" and q["times_seen"] == 1 and q["options"] == ["Yes", "No"]  # check the fixture's real options
assert c.post("/api/answers", json={"question": q["question"], "answer": "No"}).status_code in (200, 201)
ticks(lambda: statuses()[job_id] == "ready")           # filled by the re-plan, nothing submitted
assert c.get("/api/questions").get_json() == [] and COUNTS["POST /post"] == 0
```

## State of the Art

| Old Approach (Phase 5) | Current Approach (Phase 6) | Changed | Impact |
|------------------------|----------------------------|---------|--------|
| Tick claims the best queued job every tick | Tick opens only requested jobs | D-01/D-04 | `_start`, `claim_next`, `next_queued_id` leave production code |
| Closed tab -> `queued` + 10 min cooldown, auto reopen | Closed tab -> `queued`, stays Waiting | D-02 | No in-memory cooldown to lose on restart |
| Restart requeues and refills | Restart requeues, nothing refills | D-03 | `reset_fill` unchanged, only the comment |
| Freed slot starts the next job | Nothing starts | D-04 | Phase 5 D-24 last clause and D-26 last sentence are void |

**Deprecated:** Phase 5 D-03, D-26 (auto-start sentence), D-27 and the D-24 "slot frees so the next queued job starts" clause. `05-CONTEXT.md` stays as history; 06-CONTEXT supersedes it.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Chrome/Edge on Windows may not raise the OS window on `Page.bringToFront`; `Target.activateTarget` might | Pitfall 6 | D-05 "bring to front" looks like a no-op to the person; needs the Windows human check and possibly the CDP fallback |
| A2 | `collections.deque` append/popleft are thread-safe for one producer thread and one consumer (documented behaviour) | Pattern 2 | A lost or duplicated request: negligible, ids are idempotent through the guarded claim |
| A3 | No real end-user data exists in `unanswered`, so legacy rows without links may disappear from the box | Runtime State | A legacy question is missing until a form asks again |
| A4 | Flask's server handles requests on separate threads, so `POST /open` blocking up to 60 s does not stall the page poll | Pattern 3 | A blocked poll during a long browser launch; `google-signin` already relies on the same assumption |
| A5 | `Target.createTarget` without `background` opens the new tab active in the existing window (CDP default) | Pitfall 6 | A newly queued job's tab opens behind the current tab |

## Open Questions (RESOLVED)

1. **Link table or minimal `options`-only change?**
   - Known: link table gives an honest count and drops finished jobs' questions; minimal is about 15 lines smaller.
   - Unclear: whether the person minds stale counts.
   - Recommendation: link table (D-02 makes reopening routine, which inflates the minimal version).
   - RESOLVED: link table `unanswered_jobs` (06-02-PLAN objective).
2. **Route names.** CONTEXT suggests `POST /api/queue/<id>/open`. This research uses `/api/jobs/<id>/open|skip|applied` so the UI's existing `/api/jobs/${id}/${action}` pattern and `job_action` serve all of them. Either works; pick one and keep the UI consistent.
   - RESOLVED: `/api/jobs/<id>/open|skip|applied` (06-01-PLAN Task 1).
3. **API-marked applied skips answer capture.** Acceptable per CONTEXT (D-09 gives a button, not a capture promise); the in-tab bar still captures.
   - RESOLVED: accepted as a `# ponytail:` ceiling (06-01-PLAN Assumptions).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | all backend | yes | 3.9.6 (.venv); code must also run on 3.12 | none needed |
| Node / npm | UI build, `npm test` | yes | v22.14.0 | none needed |
| Google Chrome | live autofill tests, smoke test | yes | 158.x on this Mac | tests print `live browser: skipped` when absent |
| Microsoft Edge | Windows target | no (Mac dev) | - | Chrome; Edge on Windows is a human check (Phase 5 note) |
| Playwright | live tests | yes | 1.60.0 | none |
| pytest | optional | yes | 8.4.2 | project runs plain-assert scripts instead |

Baseline measured 2026-11-21: `api/test_api.py` ok 64 tests (1.5 s); `ui` `npm test` 92 pass (0.12 s); `api/test_autofill.py` ok 59 tests in 87.8 s (one flaky stop on an earlier run, see Pitfall 9). `test_ui_smoke.py` has 33 `test_` functions and was not rerun (needs a fresh build). A Chrome on `api/data/browser-profile` was already running (the person's own app); the tests use a temp profile and do not touch it. [VERIFIED: commands run this session]

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Plain `assert` scripts run as `python <file> [test names]`; `node --test` for UI units; Playwright smoke script (project convention, see 05-VALIDATION.md) |
| Config file | none (`ui/package.json` `test` script runs `node --experimental-strip-types ... --test "src/**/*.test.ts"`) |
| Quick run command | `.venv/bin/python api/test_api.py` (no browser, ~2 s) and `.venv/bin/python api/test_autofill.py <names>` (filtered, 3-20 s) |
| Full suite command | `for f in test_core test_api test_watcher test_gmail test_details test_autofill; do .venv/bin/python api/$f.py \|\| exit 1; done` then `npm --prefix ui test`, `npm --prefix ui run lint`, `npm --prefix ui run build`, `.venv/bin/python api/test_ui_smoke.py` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| QUEUE-01 | `GET /api/queue` returns queued + fill-status jobs oldest first with `status`, `reason`, `open`; `open` false for `queued`; survives `reset_fill` (restart) | unit (Flask client) | `.venv/bin/python api/test_api.py test_queue_list test_queue_survives_restart` | ❌ Wave 0 (new tests in existing file) |
| QUEUE-01 | `POST /open` on a queued job opens a tab past the cap; on an open job fronts it with no second tab; 404/409 errors | live | `.venv/bin/python api/test_autofill.py test_continue_opens_past_cap test_continue_fronts_open_tab test_open_errors` | ❌ Wave 0 |
| QUEUE-02 | `GET /api/questions`: most-seen first, options round-trip, drop when jobs leave the queue, drop when a saved answer now matches, a reopen does not raise the count | unit | `.venv/bin/python api/test_api.py test_questions_list test_record_unanswered_options` | ❌ Wave 0 |
| QUEUE-03 | `POST /api/answers` then `replan()` fills an open form that asked it and the job turns `ready`; Waiting job uses it when continued; nothing submitted | live | `.venv/bin/python api/test_autofill.py test_answer_fills_open_form test_replan_unit` | ❌ Wave 0 |
| QUEUE-04 | `skip` from each queue status, tab closes, 409 from `new` / `applied`; `undo` of skipped returns `queued` and does not reopen; `applied` leaves the tab open | unit + live | `.venv/bin/python api/test_api.py test_skip_applied_undo` and `.venv/bin/python api/test_autofill.py test_skip_closes_tab test_mark_applied_keeps_tab` | ❌ Wave 0 |
| D-01, D-06 | Queue opens the tab on the next tick; cap full leaves the rest Waiting and they never open on later ticks | live | `.venv/bin/python api/test_autofill.py test_queue_opens_tab test_cap_waiting` | ❌ Wave 0 (replaces `test_cap_live`) |
| D-02, D-03, D-04 | Closed tab / closed window / restart leave `queued`; no tab opens on 5+ ticks; freeing a slot starts nothing | live + unit | `.venv/bin/python api/test_autofill.py test_tab_close_stays_waiting test_window_close_stays_waiting test_startup_reset test_idle_never_starts_browser` | ❌ rewrites |
| D-14 | `options` stored (JSON), bounded, `NULL` when none; legacy table gets the column | unit | `.venv/bin/python api/test_api.py test_unanswered_options_column` | ❌ Wave 0 |
| UI-SPEC pure logic | `statusLine`, `choiceMode`, `timesAsked`, open/waiting split | unit | `npm --prefix ui test` | ❌ Wave 0 (`ui/src/lib/queue.test.ts`) |
| UI-SPEC page | Questions box drafts survive a poll; Skip toast and Undo; Mark-as-applied confirm; empty and error states; no horizontal scroll at 320 px | browser smoke | `npm --prefix ui run build && .venv/bin/python api/test_ui_smoke.py test_queue_page test_queue_skip_undo test_queue_answer test_queue_layout_320` | ❌ Wave 0 |
| Never auto-submit | `COUNTS["POST /post"] == 0` in every live test above | live | included in each | existing pattern |

### Sampling Rate
- **Per task commit:** the task's own named tests from the table (each under 30 s; split any live command that goes over).
- **Per wave merge:** `test_api`, `test_core`, the filtered `test_autofill` set, `npm --prefix ui test` and `lint`.
- **Phase gate:** the full suite command above, green, before `/gsd-verify-work`. The full `test_autofill.py` is about 90 s and runs once as the gate.
- **Human check (end-of-phase, `human_verify_mode`):** on the Windows PC: queue a job (tab opens), close its tab (stays Waiting, nothing reopens), Continue (opens; with the tab already open it comes to the front, **verify the window actually raises**), answer a question (the open form fills, nothing submitted), Skip then Undo, restart the app and see the queue intact and the old tab lingering.

### Wave 0 Gaps
- [ ] New test functions listed above (no new framework or config needed).
- [ ] `reset_autofill` clears `REQUESTS`.
- [ ] `ui/src/lib/queue.test.ts` with its module `queue.ts`.
- [ ] A seeded fixture with a radio or select question for the options test: `/form_a` already has the visa question; confirm its real option list before asserting it.

## Security Domain

`security_enforcement` is on (ASVS level 1, block on high).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | Single-user local app, no login (CLAUDE.md) |
| V3 Session Management | no | No sessions |
| V4 Access Control | yes | `local_only` `before_request` rejects non-local Host or Origin for every `/api/` path, so new POST routes inherit DNS-rebinding and cross-site protection [VERIFIED: api/app.py:31-40] |
| V5 Input Validation | yes | Route ids are `<int:...>`; actions are an `any(...)` converter; answers go through `check_answer_body` + `save_answer` (300-char and company rules); `options` bounded in `record_unanswered` |
| V6 Cryptography | no | None added |
| V12/V13 files and API | yes | Errors are `{"error": ...}` with 4xx/5xx (`CheckedClient` in test_api enforces it for every new route) |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Another website POSTs `/api/jobs/<id>/open` to make the PC open a page | Spoofing / Elevation | `local_only` Host and Origin check; the URL opened is the stored job URL only, passed through `core.http_url` in `_open_slot` (autofill.py:265) |
| A malicious form page returns huge or odd `options` | Tampering / DoS | Cap count and length, store only strings, render through React text nodes (no HTML) |
| A page-controlled option string is posted back as an answer | Tampering | `save_answer` length and company checks; `select_option(label=...)` only matches existing options |
| `Mark as applied` / `Skip` flip a job the person did not touch | Repudiation | Guarded transitions (`AND status IN (...)`), 409 otherwise; local single-user |
| The app clicks Submit | Elevation | Nothing here clicks: Continue opens/fronts a tab; the existing `_pick_apply` and `FINAL_RE` rules are untouched; every live test asserts `COUNTS["POST /post"] == 0` |

## Sources

### Primary (HIGH confidence)
- In-repo files read in full this session: `api/autofill.py`, `api/db.py`, `api/app.py`, `api/browser.py`, `api/autofill.js` (scan/sig/bar sections), `api/core.py` (normalise, find_answer, map_option, answer_block_reason), `api/test_autofill.py` (fixtures, `ticks`, `queue`, lifecycle tests), `api/test_api.py` (transition and answers tests), `api/test_ui_smoke.py` (structure), `ui/src/usePoll.ts`, `useJobActions.ts`, `api.ts`, `App.tsx`, `components/UndoToast.tsx`, `lib/errors.ts`, `lib/jobsFeed.ts`
- Phase docs: `06-CONTEXT.md`, `06-UI-SPEC.md`, `05-CONTEXT.md`, `05-VALIDATION.md`, `REQUIREMENTS.md`, `ROADMAP.md`, `UI-MAP.md`, `STATE.md`, quick-task SUMMARYs 261121-psv, qy7, slu
- Playwright 1.60.0 driver source (`.venv/lib/python3.9/site-packages/playwright/driver/package/lib/coreBundle.js`): `doCreateNewPage` and Chromium `bringToFront`
- Commands run: `test_api.py` (64 ok), `npm test` (92 pass), `test_autofill.py` (59 ok in 87.8 s)

### Secondary (MEDIUM confidence)
- playwright.dev/python/docs/api/class-page: "Brings page to front (activates tab)."
- Web search results on `bring_to_front` vs OS window focus (Playwright issues, Mozilla CDP discussion, Playwright PR on background `createTarget`)

### Tertiary (LOW confidence)
- `Target.activateTarget` focusing the OS window (A1) and CDP default foreground tab creation (A5): from search results and training knowledge only.

Research seam (`research-plan` / `research-store`) was not used: no external library documentation was needed; the questions were answered from the repo, the installed Playwright driver, and one web search.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH, no new packages, versions read from the repo
- Architecture: HIGH, every integration point (`_start`, `_reap`, `_requeue`, `fill_set`, `record_unanswered`, `_fill_pass`) was read and the proposed edits follow existing patterns
- Pitfalls: HIGH for code and tests, MEDIUM for OS-level window focus

**Research date:** 2026-11-21
**Valid until:** 2026-12-21 (stable; re-check only if the Playwright pin changes)
