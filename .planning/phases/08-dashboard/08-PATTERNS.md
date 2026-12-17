# Phase 8: Dashboard - Pattern Map

**Mapped:** 2026-12-17
**Files analyzed:** 16 (new or modified)
**Analogs found:** 16 / 16 (the research already holds verified code for most; this maps each to a tracked in-repo analog)

All analog paths below are git-tracked (checked with `git ls-files`). `api/static/` is now TRACKED (research Pitfall 12 said it was ignored; that is out of date). Every `ui/src` task must run `npm --prefix ui run build` and stage `api/static` in the same commit, and UI plans must run sequentially. Nothing is committed without the user's approval.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `api/db.py` (SCHEMA + `status_events`, `init_db` backfill, `_log_status`, `set_status`, `fill_set`, `stats`, `list_unanswered`) | model/service | CRUD, transform | itself (`set_status` 318, `fill_set` 356, `stats` 213, `list_unanswered` 490) | exact |
| `api/app.py` (`questions_list` `?all=1`) | route | request-response | `questions_list` at 281-283 | exact |
| `api/test_api.py` | test | request-response | existing `test_stats_*` (324-343) | exact |
| `api/test_autofill.py` | test | event-driven | `test_fill_set_guard`, `test_startup_reset` | exact |
| `api/test_ui_smoke.py` | test | request-response | `test_shell_navigation` (~199), `test_queue_answer`, `FAULTS` (~41) | exact |
| `ui/src/lib/dashboard.ts` (+ `.test.ts`) | utility | transform | `ui/src/lib/queue.ts` + `queue.test.ts` | role-match |
| `ui/src/lib/queue.ts` (+ test) | utility | transform | itself, line 56 `timesAsked` | exact |
| `ui/src/components/QuestionsBox.tsx` | component | CRUD | itself (lines 11, 47-48) | exact |
| `ui/src/components/StatTiles.tsx` | component | transform | `ui/src/components/SourceStatus.tsx` (`<ul className="sources">`) | role-match |
| `ui/src/components/SourceTable.tsx` | component | transform | `SourceStatus.tsx` | role-match |
| `ui/src/pages/Dashboard.tsx` | page | request-response, polling | `ui/src/pages/Queue.tsx` | exact |
| `ui/src/App.tsx` | route | request-response | itself, lines 117-119 | exact |
| `ui/src/index.css` (`/* Dashboard */`) | config/style | n/a | `.sources` block, lines 204-207 | role-match |
| `api/static/**` | build artifact | n/a | `npm --prefix ui run build` output | n/a |

## Pattern Assignments

### `api/db.py` (model/service, CRUD)

**Analog:** same file. Copy the research's verified snippets (Patterns 1-3 in 08-RESEARCH.md); the anchors in the current file are below.

**Write point 1: `set_status`** (lines 318-336). The event goes inside the existing `with conn:`, right after the guarded UPDATE:
```python
    with conn:
        cur = conn.execute(
            "UPDATE jobs SET status = ?, status_changed_at = datetime('now') WHERE id = ? AND status IN (%s)"
            % ",".join("?" * len(allowed)),
            (to, job_id) + allowed,
        )
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
```
Add `if cur.rowcount == 1 and action == "undo": DELETE latest event with status IN allowed` else `_log_status(conn, job_id)`. For undo, `allowed` is already rebound to `("skipped",)` for a skipped job, so reuse that variable.

**Write point 2: `fill_set`** (356-365). Single UPDATE in `with conn:`; add `if cur.rowcount == 1 and to == "applied": _log_status(conn, job_id)`. Do NOT touch `claim_job` (351) or `reset_fill` (368-372) (D-01).

**Guarded-UPDATE style to keep** (`claim_job`, 351): `"... WHERE id = ? AND status IN (%s)" % ",".join("?" * len(QUEUE_STATUSES))`.

**Schema:** add `CREATE TABLE IF NOT EXISTS status_events (...)` inside the `SCHEMA = """` string (line 27, before `settings`). The backfill goes in `init_db` (line 87) just before `seed_answers(conn)` (line 113), as a `with conn:` block.

**`stats()`** (213-227): replace the whole body. Today it returns `{"days": 7, "found": {total, by_source}, ...}` and has a ponytail comment (214-215) to delete. New shape is `{days, this_week, last_week}`, with `avg_score`.

**`list_unanswered`** (490-): add a `statuses` parameter defaulting to `QUEUE_STATUSES`. Only this part changes:
```python
" AND j.status IN (%s)" % ",".join("?" * len(QUEUE_STATUSES)), QUEUE_STATUSES
```
Also update or remove the `unanswered_jobs` ponytail comment near lines 59-60 (it suggests pruning). Add the Pitfall 7 `# ponytail:` note. Optional: memoise `core.find_answer` per `(question, options)`.

**Style:** ponytail comments of the form `# ponytail: ...`, and `08 D-xx` tags in comments as 06 used `06 D-03`. Python 3.9: use `typing.Tuple`/`List`/`Optional` (as at line 490), no `X | Y`.

---

### `api/app.py` (route, request-response)

**Analog:** lines 281-283.
```python
@app.get("/api/questions")
def questions_list():
    return jsonify(db.list_unanswered(get_db()))
```
Change to `db.list_unanswered(get_db(), db.STATUSES if request.args.get("all") == "1" else db.QUEUE_STATUSES)`. `stats_get` (116-118) is unchanged and returns the new shape. `POST /api/questions` is unchanged. Errors stay `jsonify(error=...)` with a status code.

---

### `api/test_api.py`, `api/test_autofill.py`, `api/test_ui_smoke.py` (tests)

**Analogs:** the existing tests listed in the table. Rewrite `test_stats_found_window` (324), `test_stats_status_counts` (334) and the line ~288 `["applied"]["total"]` assertion for `this_week`/`last_week`. Move events into last week with `UPDATE status_events SET at = datetime('now', '-8 days') WHERE job_id = ?`. Raw-SQL status writes no longer log events, so use `db.set_status` or the API. Add event assertions to `test_fill_set_guard` and `test_startup_reset`. In smoke: add `"stats": False` to `FAULTS` and the `fresh()` reset, add `db.stats = faulty("stats", db.stats)` next to the other patches, and change the `/dashboard` placeholder assertion and the `Asked on` wording (D-15). Run: `.venv/bin/python api/test_api.py`.

---

### `ui/src/lib/dashboard.ts` (+ `dashboard.test.ts`) (utility, transform)

**Analog:** `ui/src/lib/queue.ts` (types exported at the top, pure arrow functions) and `queue.test.ts` (header below).
```ts
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { ... } from './queue.ts'   // always the .ts extension on imports
```
`queue.ts` line 1 shows the type-next-to-helpers style: `export type Question = {...}`. Import `sourceLabel` from `./jobText.ts` (line 12). Copy the verified body from 08-RESEARCH.md Pattern 4. Test with `npm test` (`node --test`, strip-types).

### `ui/src/lib/queue.ts` (D-15)

Line 56 current:
```ts
export const timesAsked = (n: number) => `Asked on ${n} application${n === 1 ? '' : 's'}`
```
Change to `Asked in`. Update `queue.test.ts` lines ~73-74 and the smoke strings in the same task. The spec's wording is `Asked in {n} applications`; keep the singular rule unless UI-SPEC says otherwise.

---

### `ui/src/components/QuestionsBox.tsx` (component, CRUD)

**Analog:** itself. Current line 11:
```tsx
export default function QuestionsBox({ questions, onSaved }: { questions: Question[]; onSaved: (question: string) => void }) {
```
and lines 47-48 hold the hard-coded heading and hint:
```tsx
<h2 id="questions" tabIndex={-1}>Questions to answer ({open.length})</h2>
<p className="hint">Application forms asked these and Job Helper had no saved answer. ...</p>
```
Add `heading?`/`hint?` props with defaults equal to today's strings (module constants `QUEUE_HEADING`, `QUEUE_HINT`). Keep `id="questions"`. Focus fallback `main h1` (line 39) means the Dashboard `h1` must always render.

---

### `ui/src/pages/Dashboard.tsx` (page, polling request-response)

**Analog:** `ui/src/pages/Queue.tsx`.

**Imports** (Queue 1-11):
```tsx
import QuestionsBox from '../components/QuestionsBox.tsx'
import UndoToast from '../components/UndoToast.tsx'
import type { Question } from '../lib/queue.ts'
import { usePoll } from '../usePoll.ts'
```
**Two independent polls** (Queue 15-17): `usePoll<Stats>('/api/stats')`, `usePoll<Question[]>('/api/questions?all=1')` at the default 30 s. One failing never blanks the other.

**Error and loading blocks** (Queue 94-102), reuse the wording style:
```tsx
{((data && error) || (questions.data && questions.error)) && <p role="status">Could not refresh. Showing the last list. Trying again soon.</p>}
<div aria-busy={!data && !error}>
  {!data && !error && <p role="status">Loading your queue…</p>}
  {!data && error && (
    <div role="alert">
      <p>Could not load your queue. Is the app still running?</p>
      <button type="button" className="btn btn-secondary" onClick={queue.refresh}>Try again</button>
    </div>
  )}
```
**Deep-link focus** (Queue 23): `useHashTarget(!!data && !!questions.data)`, only needed if the Dashboard is deep-linked (research says nothing links to `/dashboard#questions`, so skip it).

**QuestionsBox use** (Queue 103-112): same conditional, `onSaved` shows a toast then refreshes the gaps poll.

**Toast slot** (Queue 136-138), the Dashboard version has no undo:
```tsx
<div className="toast-region" role="status" aria-live="polite">
  {toast && <UndoToast key={toast.key} text={toast.text} onClose={closeToast} />}
</div>
```
**Empty state link** (Queue 117): `<a className="accent-link" href="/setup" onClick={onLinkClick}>Go to Setup</a>` with `onLinkClick` from `../router.ts`. `<h1 tabIndex={-1}>Dashboard</h1>` renders in every state (`App.tsx:65` focuses `main h1`).

### `ui/src/components/StatTiles.tsx`, `SourceTable.tsx` (component, transform)

**Analog:** `ui/src/components/SourceStatus.tsx` (renders `<ul className="sources">` with `.source-name` and `.hint`; props down, no state). Use classes `tiles`/`tile` and `source-table` (NOT `.sources`, which is `display: grid` at `index.css:204`). Rendering snippets (delta line, avg tile) are in 08-RESEARCH.md Pattern 4. Use native `<progress className="bar" aria-hidden>`, no inline styles.

---

### `ui/src/App.tsx` (route)

**Current state (after commit 221c827), what to change:** `PAGES` (13-20) now starts with `'/setup': 'Setup'` and the nav filter at line 92 hides Setup once `allDone(setup.data)`. The Dashboard entry stays in place at `'/dashboard': 'Dashboard'`; nav code is untouched. Only two edits:

1. Add `import Dashboard from './pages/Dashboard.tsx'` in the alphabetical page imports (between lines 4 and 5, before `Jobs`).
2. Replace lines 117-119:
```tsx
        {path === '/dashboard' && (
          <Placeholder name={title} body="This page is not built yet. It will arrive in a later update." />
        )}
```
with `{path === '/dashboard' && <Dashboard />}`. `Placeholder` (22-30) stays for the 404 at line 120. Note: the research cited stale line numbers (113-115) for this block; use 117-119. No props are needed (Queue is rendered the same way at line 116: `<Queue />`).

---

### `ui/src/index.css` (style)

**Analog:** lines 201-207: `section .hint { margin-top: var(--space-sm); }` and the `.sources` block with `.sources .hint { margin: 0; }`. Append a `/* Dashboard */` block at the end of the file, with tokens only. The CSS draft is in 08-RESEARCH.md "Code Examples". Needed overrides: `.tile .hint { margin: 0 }`, and the two progress pseudo-element fills as separate rules.

## Shared Patterns

### Transactional writes in db.py
**Source:** `api/db.py` `set_status` 318-336, `fill_set` 356-365. All status changes happen in `with conn:` plus one guarded `UPDATE ... AND status IN (...)`, then check `cur.rowcount == 1`. Log events only inside these, never from `app.py` or `autofill.py`.

### Error and loading UI
**Source:** `ui/src/pages/Queue.tsx` 94-102. `role="status"` for stale data, `role="alert"` plus a `Try again` button for a first-load failure. Use `messageFor` from `../lib/errors.ts` for caught request errors.

### Polling
**Source:** `ui/src/usePoll.ts`. `usePoll<T>(url, intervalMs = 30000)` returns `{data, error, loading, refresh}`; a failed poll keeps the last data.

### Flask errors
`jsonify(error="...")`, status 4xx or 5xx, never 200 with an error key (CLAUDE.md).

### Build and style gates
`npm --prefix ui run build` then stage `api/static` with the source (tracked, `api/test_setup.py` fails when stale). `npm test` for lib tests, `oxlint` per `.oxlintrc.json`. TS: `noUnusedLocals`, no trailing semicolons.

## No Analog Found

None. The nearest thing to a gap is the `<progress>` bar styling (no existing bar in `index.css`); use the research's CSS, and A3 in its assumptions log marks this for the human check on Windows/Edge.

## Metadata

**Analog search scope:** `api/*.py`, `ui/src/{pages,components,lib}`, `ui/src/App.tsx`, `ui/src/index.css`
**Files read:** `App.tsx`, `Queue.tsx`, `QuestionsBox.tsx`, targeted ranges of `db.py`, `app.py`, `queue.ts`, `queue.test.ts`, `jobText.ts`, `usePoll.ts`, `index.css`
**Pattern extraction date:** 2026-12-17
