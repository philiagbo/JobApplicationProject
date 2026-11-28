# Phase 6: Apply Queue API - Pattern Map

**Mapped:** 2026-11-21
**Files analyzed:** 16 (all analogs verified git-tracked)
**Analogs found:** 15 / 16

06-RESEARCH.md already holds the target code for the backend (Patterns 1-7). This file points each new or changed file at the real analog to copy from. Line numbers are as read on 2026-11-21.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `api/db.py` (QUEUE_STATUSES, TRANSITIONS+skip/applied, list_queue, claim_job, list_unanswered, record_unanswered w/ options+job_id, init_db ALTER, SCHEMA link table) | model | CRUD | itself: `set_status` 303-316, `claim_next` 330-338, `fill_set` 341-350, `reset_fill` 353-357, `record_unanswered` 455-461, `init_db` 76-87 | exact |
| `api/autofill.py` (REQUESTS, request_open, _open_wanted, _open_job, open_job, replan; delete _start/_cooling/COOLDOWN) | service | event-driven | itself: `_start` 235-255, `_requeue` 195-198, `_open_slot` 264-279, `start_signin` 152-168 | exact |
| `api/app.py` (GET /api/queue, GET /api/questions, POST /api/jobs/<id>/open, skip+applied in job_action, replan after answers) | route | request-response | `job_action` 197-207, `google_signin_post` 332-344, `answers_post` 215-225 | exact |
| `api/test_api.py` (queue, questions, skip/applied/undo tests) | test | request-response | `test_queue_and_undo` 256-260, `test_invalid_transitions_409` 263-271 | exact |
| `api/test_autofill.py` (rewrite cooldown tests, add live open/continue/skip/answer tests) | test | event-driven | `reset_autofill` 181-192, `ticks` 233, `queue` 339, `test_tab_close_requeues` ~517, `test_external_skip_closes_tab` ~678 | exact |
| `api/test_ui_smoke.py` (queue page tests) | test | request-response | `fresh`/`seed_jobs`/`new_page`/`no_hscroll` 75-105, `test_shell_layout_320` 137 | exact |
| `ui/src/pages/Queue.tsx` | component (page) | request-response + polling | `ui/src/pages/Jobs.tsx` | role-match |
| `ui/src/components/QuestionsBox.tsx` | component | request-response | `ui/src/pages/Profile.tsx` answers list, `ui/src/components/Field.tsx` | role-match |
| `ui/src/components/QueueRow.tsx` | component | request-response | `ui/src/components/JobCard.tsx` (actions, errors, `is-leaving`) | role-match |
| `ui/src/lib/queue.ts` + `queue.test.ts` | utility + test | transform | `ui/src/lib/jobsFeed.ts` + `jobsFeed.test.ts`, `errors.test.ts` | exact |
| `ui/src/useJobActions.ts` (extend or copy for skip/applied) | hook | request-response | itself | exact |
| `ui/src/api.ts` (QueueJob, Question types) | utility | n/a | itself (`Job` at line 15) | exact |
| `ui/src/App.tsx` (replace `/queue` Placeholder, line 92) | component | n/a | `<Profile onSaved=...>` branch, lines 89-91 | exact |
| `ui/src/index.css` (`/* Apply queue */` block) | config | n/a | `.job-row` 341-343, `.toast` 348, `.empty-panel` 259, `input[type=text]` 134 | exact |
| `api/autofill.py` `start()` comment D-27 to D-03 | service | n/a | itself 782-790 | exact |
| (Windows human check for `bring_to_front`) | n/a | n/a | none | no analog |

## Pattern Assignments

### `api/db.py` (model, CRUD)

**Transitions and guarded UPDATE** (lines 295-316): extend this dict and keep `set_status` shape; add the skipped-undo special case from RESEARCH Pattern 1 before the UPDATE.
```python
STATUSES = ("new", "dismissed", "queued", "filling", "ready", "needs_input", "applied", "skipped")
TRANSITIONS = {
    "dismiss": (("new",), "dismissed"),
    "queue": (("new",), "queued"),
    "undo": (("dismissed", "queued"), "new"),
}
def set_status(conn, job_id: int, action: str) -> dict:
    allowed, to = TRANSITIONS[action]
    with conn:
        cur = conn.execute(
            "UPDATE jobs SET status = ?, status_changed_at = datetime('now') WHERE id = ? AND status IN (%s)"
            % ",".join("?" * len(allowed)), (to, job_id) + allowed)
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None: raise KeyError(job_id)
    if cur.rowcount != 1: raise ValueError("Cannot %s a job that is %s" % (action, row["status"]))
    return job_dict(row)
```
Note: `FILL_STATUSES` is defined at line 319, after `TRANSITIONS`; move it above (RESEARCH Pattern 1).

**claim_job** copies `claim_next` (330-338): same guarded `UPDATE ... SET status='filling', fill_reason=''` then `get_job(conn, job_id) if cur.rowcount == 1 else None`, but takes a `job_id` and `status IN QUEUE_STATUSES`. status_changed_at is deliberately not touched.

**Schema change without migrations** (init_db 85-87): copy the guarded ALTER for `unanswered.options`:
```python
if "fill_reason" not in [r[1] for r in conn.execute("PRAGMA table_info(jobs)")]:
    with conn:
        conn.execute("ALTER TABLE jobs ADD COLUMN fill_reason TEXT NOT NULL DEFAULT ''")
```
`unanswered_jobs` goes in `SCHEMA` as `CREATE TABLE IF NOT EXISTS` next to `unanswered` (line ~51).

**record_unanswered** (455-461) is replaced by the RESEARCH Pattern 4 version (options JSON, job_id link, bounded). Keep the `core.normalise(...)[:core.MAX_QUESTION_CHARS]` and `with conn:` ON CONFLICT shape. Only call site: `api/autofill.py` ~576-578 (`db.record_unanswered(conn, q)` becomes `(conn, q, d["options"], slot.job["id"])`).

**reset_fill** (353-357): no code change, docstring D-27 becomes D-03.

---

### `api/autofill.py` (service, event-driven)

**Delete:** `COOLDOWN` (61), `_cooling` (182-187), `COOLDOWN[...]` lines in `_requeue` (197) and `_start` (253), the `COOLDOWN.pop` loop in `start_signin`, `_start` (235-255), `REQUEUE_COOLDOWN_SECONDS`.

**_requeue after change** (copy 195-198 minus the cooldown line):
```python
def _requeue(conn, slot):
    db.fill_set(conn, slot.job["id"], "queued")
    _drop(slot)
```

**_open_job failure branch**: lift the body of `_start`'s `except` (241-254: pop slot, `PAGES.pop`, close page, `_UNCLAIM.add`, `_unclaim`) into the shared `_open_job`; drop the cooldown line.

**Browser-thread entry point shape** (copy from `start_signin`, 152-168, which `app.py` already awaits via `browser.submit`): `open_job(pw, job_id)` follows the same signature and sign-in guard. Use `with closing(db.connect()) as conn:` like `_busy` (752).

**_busy / _drain** (748-768): `_busy` becomes `bool(slots or _UNCLAIM or REQUESTS)`; remove the DB read. `_drain`/`_loop` unchanged.

**Event handlers only record** (Phase 5 Pitfall 1): `replan()` writes `slot.sig = None; slot.next_sig_at = 0.0` only, never a `page` call.

**_reap** (209-233): unchanged. It already closes a slot whose status left `FILL_STATUSES` (skip) and drops without closing on `applied`.

---

### `api/app.py` (route, request-response)

**job_action** (197-207): widen the converter and swap the wake for `request_open`:
```python
@app.post("/api/jobs/<int:job_id>/<any(dismiss, queue, undo, skip, applied):action>")
def job_action(job_id, action):
    try:
        job = db.set_status(get_db(), job_id, action)
        if action == "queue":
            autofill.request_open(job_id)
        return jsonify(job)
    except KeyError:
        return jsonify(error="Job not found"), 404
    except ValueError as e:
        return jsonify(error=str(e)), 409
```

**POST /open** copies `google_signin_post` (332-344) exactly for the future/timeout handling:
```python
fut = browser.submit(lambda pw: autofill.open_job(pw, job_id))
try:
    fut.result(timeout=browser.RESULT_TIMEOUT_SECONDS)
except browser.BrowserUnavailable as e:
    return jsonify(error=str(e)), 503
except concurrent.futures.TimeoutError:
    fut.cancel()
    return jsonify(error="The job browser is busy. Try again in a minute."), 503
```
Add the 404/409 pre-check from RESEARCH Pattern 3.

**GET routes**: copy `answers_list` (210-212): `return jsonify(db.list_queue(get_db()))`, `return jsonify(db.list_unanswered(get_db()))`.

**answers_post / answers_put** (215-239): add `autofill.replan()` after the successful save only (not in the `except ValueError` branch). `answers_post` currently returns inside `try`/after it, so insert before `return jsonify(row), ...`.

**Guard**: `local_only` (line 32) already covers all `/api/` POSTs; nothing to add.

---

### `api/test_api.py` (test, request-response)

**Analog:** `test_queue_and_undo` / `test_invalid_transitions_409` (256-271). Helpers: `seeded()`, `sql(...)`, `fresh_client()`; `CheckedClient` (line 25) enforces `{"error": ...}` bodies on 4xx/5xx.
```python
def test_queue_and_undo():
    c, ids = seeded()
    i = ids["Data Analyst"]
    assert c.post("/api/jobs/%d/queue" % i).get_json()["status"] == "queued"
    assert c.post("/api/jobs/%d/undo" % i).get_json()["status"] == "new"
```
Copy this style for `test_queue_list`, `test_skip_applied_undo`, `test_questions_list`. Plain `assert`, no fixtures; add test names to the `__main__` runner if the file uses a list.

---

### `api/test_autofill.py` (test, event-driven)

**Harness to copy** (lines 181-240, 339-342):
- `reset_autofill(pw)`: add `autofill.REQUESTS.clear()` and remove `autofill.COOLDOWN.clear()`.
- `ticks(until, timeout)` drives `browser.submit(autofill.tick)` by hand.
- `queue(client, *ids)` posts `/queue` (200); it now also fills `REQUESTS`, so most live tests need no edit.
- Every live test asserts `COUNTS["POST /post"] == 0` (never submits).

Rewrite per RESEARCH Pitfall 1 table: `test_cap_live`, `test_tab_close_requeues`, `test_window_close_requeues_and_relaunches`, `test_external_skip_closes_tab`, remove `_cooling` assertions elsewhere. `test_idle_never_starts_browser` must still pass. Live tests skip when `live()` is False.

---

### `api/test_ui_smoke.py` (test, request-response)

**Analog:** `fresh()`, `seed_jobs(rows)`, `new_page(browser, width, scheme, view, reduced)`, `no_hscroll(page)` (75-105), `test_shell_layout_320` (137). Run `npm --prefix ui run build` first. Copy the structure for `test_queue_page`, `test_queue_skip_undo`, `test_queue_answer`, `test_queue_layout_320`.

---

### `ui/src/pages/Queue.tsx` (page, polling)

**Analog:** `ui/src/pages/Jobs.tsx`.

**Imports** (Jobs.tsx 1-16): relative imports with explicit `.ts`/`.tsx` extensions, `import type` for types, default-export components.
```tsx
import { request } from '../api.ts'
import UndoToast from '../components/UndoToast.tsx'
import { useJobActions } from '../useJobActions.ts'
```

**Loading / stale / error trio** (Jobs.tsx 99-102): copy the three-state markup, with the UI-SPEC wording:
```tsx
{feed.loaded && error && <p role="status">Could not refresh. Showing the last list. Trying again soon.</p>}
<div aria-busy={!feed.loaded}>
  {!feed.loaded && !error && <p role="status">Loading jobs…</p>}
```
**Heading focus target** (Jobs.tsx 82): `<h1 tabIndex={-1}>`.

**Toast region** (Jobs.tsx 126-128): copy as-is.
```tsx
<div className="toast-region" role="status" aria-live="polite">
  {toast && <UndoToast key={toast.key} text={toast.text} undoing={toast.undoing} onUndo={toast.failed ? undefined : actions.undo} onClose={actions.closeToast} />}
</div>
```
**Polling:** unlike Jobs (which gets its feed from `App.useJobs`), Queue owns its poll: `usePoll<QueueJob[]>('/api/queue', 5000)` and `usePoll<Question[]>('/api/questions', 5000)` (`usePoll.ts` 6: signature `(url, intervalMs = 30000)`, returns `{data, error, loading, refresh}`, keeps last data on failure). Keep file under 200 lines; split sections into the two components.

---

### `ui/src/useJobActions.ts` (hook, optimistic action + undo)

Typed to `Job` and `Action = 'dismiss' | 'queue'` (lines 7-14). Per UI-SPEC open item 5, either generalise (`Action` union + `FAIL`/`DONE` maps + id prefix) or copy. Reusable pieces to copy verbatim:

- Optimistic leave with 200 ms collapse and rollback (lines 42-62: `leave`, `setTimeout(...hide...)`, `request(...).then(setToast).catch(rollback + messageFor)`).
- Undo with cancelled pending hide (64-81), call `/api/jobs/${job.id}/undo`.
- Focus-before-hide (43-44): `document.getElementById('more-' + next)?.focus()`; the queue page uses ids `continue-{id}` instead (UI-SPEC).
- Error strings via `messageFor(e, FAIL[action])` from `ui/src/lib/errors.ts` (10-13).
- `nextFocusId(ids, id)` from `ui/src/lib/jobsFeed.ts`.

Skip copy: `Skipped "{title}".` with Undo; applied has no toast and no Undo.

---

### `ui/src/components/QueueRow.tsx` / `QuestionsBox.tsx` (components)

**Analogs:** `ui/src/components/JobCard.tsx` (row actions, inline error `role="alert"`, `.job-row` + `is-leaving` wrapper) and `ui/src/pages/Profile.tsx` / `Field.tsx` (labelled text input, inline save error). Reuse `.job-row`, `.is-leaving` (index.css 341-343), `.btn .btn-secondary` (as in UndoToast.tsx line 34), `.empty-panel`, `.accent-link`. Row actions all call `request('POST', ...)` with `messageFor` fallbacks listed in UI-SPEC.

Answer save: `request('POST', '/api/answers', { question, answer })`. Send `question` exactly as returned by the API (RESEARCH Pitfall 8); capitalise for display only. Drafts live in page state keyed by question text.

---

### `ui/src/lib/queue.ts` + `queue.test.ts` (utility, transform)

**Analog:** `ui/src/lib/jobsFeed.ts` (pure functions, `import type`, short comment lines) and `ui/src/lib/errors.test.ts` (`node:test` + `node:assert`, explicit `.ts` import). Run via `npm --prefix ui test`.
```ts
test('messageFor keeps an API error message, and falls back for anything else', () => {
  assert.equal(messageFor(new Error('Fetch already running'), 'x'), 'Fetch already running')
```
Functions required: `statusLine(status, reason)` (unknown status -> `Working`), `choiceMode(options)` (none/radio 1-4/select 5+), `timesAsked(n)`, open/waiting split.

---

### `ui/src/api.ts` and `ui/src/App.tsx`

- `api.ts`: add `QueueJob` and `Question` next to `Job` (line 15), same `export type X = {...}` style. `request<T>(method, url, body?, signal?)` is at line 71.
- `App.tsx` lines 89-94: current branch `{['/queue', '/dashboard'].includes(path) && <Placeholder .../>}`. Add `{path === '/queue' && <Queue />}` in the style of line 89-91 (`<Profile onSaved={jobs.refresh} />`), and shrink the placeholder condition to `path === '/dashboard'`.

---

### `ui/src/index.css`

Append an `/* Apply queue */` block using existing tokens only. Copy: `.job-row` collapse (341-343), `.toast` (348), `.empty-panel` (259), the text-input rule at 134 (add `select` to its selector list). New classes: `.queue-list`, `.queue-row`, `.queue-status`, `.queue-actions`, `.choices`/`.choice`, `.question`.

## Shared Patterns

### Browser-thread-only Playwright
**Source:** `api/app.py` 332-344 (`google_signin_post`) and `api/autofill.py` 748-768 (`_drain`). Flask never touches a `Page`; it calls `browser.submit(fn)` and waits with `browser.RESULT_TIMEOUT_SECONDS`, mapping `BrowserUnavailable` and `TimeoutError` to 503. Apply to: `POST /api/jobs/<id>/open`.

### Guarded status writes
**Source:** `api/db.py` 303-316, 330-350. Every transition is a single `UPDATE ... WHERE id = ? AND status IN (...)` checked by `rowcount`; the route maps `KeyError` to 404 and `ValueError` to 409. Apply to: skip, applied, undo-of-skipped, `claim_job`.

### Error shape
**Source:** `api/app.py`. `jsonify(error=...)`, status 400/404/409/503, never 200 with an error key. `CheckedClient` in `api/test_api.py` line 25 fails any new route that breaks this.

### Optimistic UI + Undo toast
**Source:** `ui/src/useJobActions.ts` 42-81, `ui/src/components/UndoToast.tsx`. Apply to: Skip on Queue rows.

### Plain-assert tests, no framework
**Source:** `api/test_api.py`, `api/test_autofill.py` (`python <file> [test names]`), `ui/src/lib/*.test.ts` (`node --test`).

## No Analog Found

| File / Need | Reason |
|---|---|
| OS-window raise on Continue for an already-open tab (D-05) | `page.bring_to_front()` only activates the tab; nothing in the repo raises the OS window. Human check on Windows, CDP `Target.activateTarget` fallback only if it fails (RESEARCH Pitfall 6, A1). |
| Radio / select answer controls (`QuestionsBox`) | No existing radio group or `<select>` in `ui/src`; follow UI-SPEC (fieldset/legend, 44px label rows) and extend the `input[type="text"]` rule in index.css for `select`. |

## Metadata

**Analog search scope:** `api/` (app, db, autofill, tests), `ui/src/` (pages, components, lib, hooks, css)
**Files scanned:** ~25
**Pattern extraction date:** 2026-11-21
