# Phase 5: Autofill Worker - Pattern Map

**Mapped:** 2026-11-20
**Files analyzed:** 11 (4 new source, 1 new test, ~6 fixtures; 4 modified)
**Analogs found:** 9 / 11 (all analog paths verified git-tracked)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `api/autofill.py` (new: scheduler thread, `tick(pw)`, `plan_field`) | service / worker | event-driven + batch | `api/watcher.py` (thread, WAKE, loop, `start()`) + `api/browser.py` (`submit`) | role-match |
| `api/autofill.js` (new: init script, scan/mark/bar) | utility (page JS) | event-driven | none | no analog |
| `api/browser.py` (+`launch_visible`) | service | request-response | `browser.launch_headless` (same file, 72-86) | exact |
| `api/core.py` (+`BOARD_DOMAINS`, `is_board`) | utility | transform | `core.never_fetch` (77-83), `NEVER_FETCH_DOMAINS` (150-151) | exact |
| `api/db.py` (+`autofill_tabs`, `fill_reason` column, `fill_set`, claim, D-27 reset, `cover_letter_text`) | model | CRUD | `db.set_status` (296-311), `init_db` guarded ALTER (77-82), `DEFAULTS`/`_clean` | exact |
| `api/app.py` (wake on queue, start in `__main__`, use shared cover-letter helper) | route/config | request-response | `job_action` (196-203), `job_cover_letter` (290-300), `__main__` (337-342) | exact |
| `api/test_autofill.py` (new) | test | request-response (fixture server + live browser) | `api/test_details.py` | exact |
| `api/tests/form_a.html`, `form_b.html`, + listing/popup, 2-page, iframe, login-wall, "Apply"-submit-button, required-empty fixtures | fixture | n/a | none (served via `test_details.py` `serve()` pattern) | no analog |

## Pattern Assignments

### `api/autofill.py` (worker, event-driven)

**Analog:** `api/watcher.py` (thread plumbing) and `api/browser.py` (queue submit).

**Module header / thread globals** (watcher.py 1-31):
```python
log = logging.getLogger("jobhelper.watcher")
# ponytail: one process-wide lock, fine for one process
FETCH_LOCK = threading.Lock()
WAKE = threading.Event()
_thread = None  # type: Optional[threading.Thread]
```
Imports to mirror: `logging, threading, time`, then `import core, db, browser` (flat modules, no package; `typing` comments for py3.9).

**Loop and error handling** (watcher.py 202-226; copy shape for `_loop`):
```python
def _details_loop():
    while True:
        DETAILS_WAKE.clear()
        try:
            worked = _details_step()
        except Exception:
            log.exception("Details step failed")
            time.sleep(DETAILS_IDLE_SECONDS)
            continue
        if worked is None:
            DETAILS_WAKE.wait(DETAILS_IDLE_SECONDS)
        elif worked:
            time.sleep(DETAILS_GAP_SECONDS)

def start() -> None:
    global _thread, _details_thread
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=_loop, name="watcher", daemon=True)
        _thread.start()
```
Per-step DB connection: `conn = db.connect()` ... `finally: conn.close()` (watcher.py ~195-199).

**Submit to the single browser thread** (browser.py 60-69): `browser.submit(tick).result(timeout=120)`. Failure type: `browser.BrowserUnavailable` (browser.py 24-25); retry delay constant `browser.START_RETRY_SECONDS`. Do NOT modify `_run` (browser.py 38-57); it blocks on `q.get()`, hence the RESEARCH scheduler-submits-ticks design (Pattern 1). RESEARCH Pattern 1/5 sketches (`_loop`, `tick`, binding handler rules) are the authority for the new logic; no codebase analog exists for pumping with `page.wait_for_timeout`.

**Playwright errors** (browser.py 9, 80, 112): `from playwright.sync_api import Error`; catch per slot/field, never abort the tick.

**Guarded status write**: copy idiom from `db.set_status` (below), not a bare `UPDATE ... WHERE id=?`.

**Reuse, don't rewrite:** `core.find_answer`, `core.cover_letter`, `core.http_url`, `core.normalise`, `db.save_answer` (raises `ValueError("Not saved: ...")` = D-22 rule), `db.cv_file_name()`, `db.cv_dir()`, `db.get_profile`.

---

### `api/browser.py` -> add `launch_visible(pw, profile_dir)` (service)

**Analog:** `launch_headless` (browser.py 72-86). Copy channel loop, `MISSING_MARKS` counting, `_unavailable` memo, `BrowserUnavailable` raise verbatim; swap `pw.chromium.launch(channel=channel, headless=True, timeout=...)` for `pw.chromium.launch_persistent_context(str(profile_dir), channel=channel, headless=False, no_viewport=True, timeout=LAUNCH_TIMEOUT_MS)`.
```python
for channel in CHANNELS:
    try:
        return pw.chromium.launch(channel=channel, headless=True, timeout=LAUNCH_TIMEOUT_MS)
    except Error as e:  # Playwright's "install" hint is never shown or followed
        missing += any(m in str(e) for m in MISSING_MARKS)
if missing < len(CHANNELS):
    raise BrowserUnavailable("Edge or Chrome could not start")
```
Do NOT attach `_guard`/`core.fetchable` routing to the visible context (it blocks LinkedIn/Indeed); gate only the job URL with `core.http_url`. Profile dir: `db.cv_dir() / "browser-profile"`.

---

### `api/core.py` -> `BOARD_DOMAINS`, `is_board(url)` (utility, transform)

**Analog:** `never_fetch` (core.py 77-83) with constants at 150-151.
```python
NEVER_FETCH_SOURCES = ("linkedin", "indeed")  # D-18: never automate these sites
NEVER_FETCH_DOMAINS = ("linkedin.com", "indeed.com")

def never_fetch(url) -> bool:
    try:
        host = (urlsplit(url or "").hostname or "").rstrip(".")
    except ValueError:
        return False
    return any(host == d or host.endswith("." + d) for d in NEVER_FETCH_DOMAINS)
```
Copy as `is_board` over `("linkedin.com","indeed.com","reed.co.uk","cv-library.co.uk","totaljobs.com")`; also treat `job["source"]` in the board names as a board (line 163 shows the `source in NEVER_FETCH_SOURCES or never_fetch(url)` combination). Leave `never_fetch` unchanged (Phase 4 uses it).

---

### `api/db.py` (model, CRUD)

**Settings default + validation** (db.py 11-21, 108-123): add `"autofill_tabs": 5` to `DEFAULTS`; extend the int branch floor logic:
```python
floor = 0 if key == "min_salary" else 1 if key.endswith("_poll_minutes") else None
if floor is not None and value < floor:
    raise ValueError("%s must be at least %d" % (key, floor))
```
Add floor 1 for `autofill_tabs` and a ceiling (~10) beside it. `test_api` asserts `GET /api/settings == db.DEFAULTS`, so it follows automatically.

**Guarded ALTER for `fill_reason`** (db.py 77-79):
```python
if "details_status" not in [r[1] for r in conn.execute("PRAGMA table_info(jobs)")]:
    with conn:
        conn.execute("ALTER TABLE jobs ADD COLUMN details_status TEXT NOT NULL DEFAULT 'pending'")
```
Copy with `fill_reason TEXT NOT NULL DEFAULT ''`. `job_dict` returns `dict(row)` so it reaches `GET /api/jobs` with no route change.

**Guarded status write idiom** (db.py 296-311, `set_status`): single `UPDATE ... WHERE id=? AND status IN (...)`, check `cur.rowcount`. Model `fill_set` and the claim (`UPDATE ... WHERE id=(SELECT ... queued ... LIMIT 1) AND status='queued'`) on this. `STATUSES` (db.py 288) already has every status; do not touch `TRANSITIONS` (user actions only).

**D-27 reset**: a standalone function called from `autofill.start()`, NOT from `init_db` (tests call `init_db` repeatedly). `status_changed_at` untouched.

**Answers**: `db.save_answer(conn, question, answer, field_type, source, company=)` (db.py 370-386) is the capture API; upsert gives D-23, and it deletes the `unanswered` row. Unanswered upsert: `INSERT INTO unanswered (question) VALUES (?) ON CONFLICT(question) DO UPDATE SET times_seen = times_seen + 1, last_seen = datetime('now')` (table at db.py ~49-54).

**Shared cover letter** (move from app.py 290-300 into `db.cover_letter_text(conn, job)`; `autofill` cannot import `app`):
```python
template = db.get_settings(conn)["cover_letter_template"]
if not template.strip():
    template = DEFAULT_COVER_LETTER.read_text(encoding="utf-8")  # Windows defaults to cp1252
return core.cover_letter(db.get_profile(conn), job, template)
```
`DEFAULT_COVER_LETTER` is defined in app.py; relocate (or compute `Path(__file__).parent / "cover_letter.txt"`) in db.py.

---

### `api/app.py` (route/config)

**Queue wake** (app.py 196-203): add `autofill.WAKE.set()` after a successful `db.set_status` when `action == "queue"`.
```python
@app.post("/api/jobs/<int:job_id>/<any(dismiss, queue, undo):action>")
def job_action(job_id, action):
    try:
        return jsonify(db.set_status(get_db(), job_id, action))
    except KeyError:
        return jsonify(error="Job not found"), 404
    except ValueError as e:
        return jsonify(error=str(e)), 409
```
**Start only in `__main__`** (app.py 337-342), beside `watcher.start()`:
```python
if not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
    watcher.start()
```
Add `autofill.start()` here; importing `app` must never start the thread. Cover-letter route (290-300) becomes `jsonify(text=db.cover_letter_text(conn, job))`.

---

### `api/test_autofill.py` (test)

**Analog:** `api/test_details.py` (plain-assert script, no pytest).

**Header/env** (test_details.py 17-45): set `os.environ["JOBHELPER_DB"]` to a temp path BEFORE importing `app/db`; `sys.path.insert(0, dirname(__file__))`; `core.ALLOW_PRIVATE_HOSTS = True` (loopback fixtures).
```python
os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "boot.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app, browser, core, db  # noqa: E402
core.ALLOW_PRIVATE_HOSTS = True  # the fixture server is on loopback
```
**Fixture server** (test_details.py 47-70): `ThreadingHTTPServer(("127.0.0.1", 0), Handler)`, `PAGES` dict, `COUNTS` Counter, `serve(path, body, ...)`. Extend with `do_POST` that increments `COUNTS["POST " + path]` for the "nothing auto-submitted" assertion; serve `api/tests/*.html` via `serve()`.

**Live-browser skip pattern** (test_details.py 745-765):
```python
try:
    browser.fetch_page(BASE + "/posting")
except browser.BrowserUnavailable as e:
    print("live browser: skipped (%s)" % e)
    return
```
Reset helper `reset_browser(REAL_START)` and `fresh()` (new temp DB per test) exist in test_details.py; copy them. Unit tests (`plan_field`, `is_board`, claim atomicity, cap validation, D-27 reset) need no browser; put them first.

**Runner** (test_details.py 1112-1116): `tests = [f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]` ... `print("ok: %d tests" % len(tests))`.

---

## Shared Patterns

### Guarded single-statement UPDATE (race protection)
**Source:** `api/db.py` 296-311 (`set_status`). **Apply to:** `fill_set`, claim, D-27 reset. `rowcount != 1` means someone else changed the row (Phase 6 skip, undo): free slot, close tab.

### Daemon thread + Event wake + `start()` guard
**Source:** `api/watcher.py` 17-31, 202-226. **Apply to:** `autofill._loop` / `autofill.start()`.

### One Playwright thread
**Source:** `api/browser.py` `submit` (60-69). **Apply to:** every Playwright call in autofill. Never call Playwright inside a binding or `on(...)` callback (RESEARCH Pitfall 1).

### `ponytail:` ceiling comments
**Source:** browser.py 84, 105-107; db.py 66-ish; watcher.py 16. **Apply to:** D-12 native-only widgets, D-21 SPA submits, binding-name residual risk, checkbox groups.

### Error responses / logging
`log = logging.getLogger("jobhelper.<name>")`; `log.exception(...)` for per-step failures and continue (watcher.py); Flask errors are `jsonify(error=...)` with 4xx (app.py 196-203). No new routes are required.

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| `api/autofill.js` | page script (scan, mark, listeners, closed-shadow bar) | event-driven | No JS served to third-party pages exists; use RESEARCH Patterns 3, 5, 8 and the init-script skeleton. Read as UTF-8 text from Python and substitute `__BINDING__`. |
| `api/tests/form_*.html` and extra fixtures | fixtures | n/a | No HTML fixtures exist (`test_details.py` inlines HTML strings via `serve()`); follow PLAN.md Verification (Form A: no cover letter + required visa select; Form B: differently worded visa question + cover-letter textarea + optional unfilled field). |
| Event pumping (`page.wait_for_timeout` per tick) and `expose_binding` | worker core | event-driven | Nothing similar exists; RESEARCH Patterns 1 and 5 (experiment-verified) are the source. |

## Metadata

**Analog search scope:** `api/*.py` (all flat modules), `.planning` Phase 3/4 decisions via CONTEXT/RESEARCH.
**Files read:** browser.py (full), watcher.py (1-80, 195-230), db.py (excerpts), core.py (excerpts), app.py (excerpts), test_details.py (1-70, 745-765, 1112-1116).
**Pattern extraction date:** 2026-11-20
