# Phase 8: Dashboard - Research

**Researched:** 2026-12-06
**Domain:** Internal integration: a SQLite status-change log written inside the existing guarded status UPDATEs, two rolling-week stats, an all-time profile-gaps query, and one React page built from existing parts
**Confidence:** HIGH. Every backend change below was applied to a scratch copy of `api/` and run against Python 3.9.6 / SQLite 3.51.0 this session. The proposed `ui/src/lib/dashboard.ts` was run under the project's `node --test` command. No external APIs and no new packages.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

### How counts are kept
- **D-01:** A new `status_events` table (job_id, status, at) gets one row per status change. It is written at the single status-write points that already set `status_changed_at`: `db.py` transition UPDATE ~line 326, and the fill/applied write ~line 363.
  - The stats count events, so "queued this week" includes jobs since applied or skipped.
  - "Found" keeps counting `jobs.created_at`.
  - The worker's internal fill statuses (filling, ready, needs_input) are not logged as events; only queued, dismissed, applied and skipped matter for stats.
  - The 06 D-03 startup reset back to queued keeps `status_changed_at`, so it must not log a new queued event.
  - **Reversibility:** reversible. It is a new table created with `CREATE TABLE IF NOT EXISTS`; dropping it loses only history.
- **D-02:** An undo deletes the job's latest event for the status being undone. A mis-swipe dismiss followed by an undo does not count as dismissed, and the same applies to queue then undo, and skip then undo.
- **D-03:** Backfill once at startup, only when `status_events` is empty: one event per existing job whose status is queued, dismissed, applied or skipped, at its `status_changed_at`. Day-one numbers then match what today's `db.stats` shows.

### What "this week" means
- **D-04:** Rolling windows: this week is the last 7 days, and last week is the 7 days before that. This is what `db.stats` already does.
- **D-05:** Only this week vs last week; no longer history.
- **D-06:** The average match score of applied jobs uses the same two windows. It shows "—" when nothing was applied in a window. `score` is frozen once a job leaves `new` (`rescore_new` only touches new jobs), so averaging `jobs.score` is fine.

### Profile gaps
- **D-07:** Every unanswered question ever asked, across all jobs: applied, skipped, dismissed and still queued. Each is counted by how many distinct applications asked it ("Asked in 4 applications").
  - A question drops off once a saved answer covers it, using the same `core.find_answer` rule as `db.list_unanswered`.
  - This needs a query without the queue-status filter. `unanswered_jobs` rows are never pruned, so the data exists.
  - The Apply queue's box keeps its open-queue-only list.
- **D-08:** Reuse `QuestionsBox` as it is: same choices, same `POST /api/questions` (which also fills open tabs). Pass the heading and hint text in as props, e.g. "Profile gaps", so the Queue page wording is unchanged.
- **D-09:** Show the top 5, then "Show more"; QuestionsBox already pages by 5.

### Layout
- **D-10:** Stat tiles: four tiles (found, queued, applied, dismissed) plus a fifth for the average score. They sit in a row on desktop and 2×2 or stacked on a phone.
  - Each tile has a large number, then a muted line like "↑ 3 from 12 last week".
  - Direction is shown with words and arrows, never colour alone.
- **D-11:** The per-source table has one row per source: name, found this week (with a proportional CSS bar) and applied this week.
  - It is sorted by found, and sources with zero in both weeks are hidden.
  - There is no chart library (PLAN.md).
- **D-12:** Order: stats first, then Profile gaps.
- **D-13:** Empty state: the tiles show 0, plus a short "No jobs yet" line linking to Setup (Phase 7) or Settings. The gaps section is hidden when there are none; QuestionsBox returns null.

### Added at UI-SPEC review (2026-12-05, user-decided)
- **D-14:** Empty-state line is `No jobs found in the last 2 weeks.` (refines D-13's "No jobs yet"; the page only sees 14 days).
- **D-15:** Times-asked wording is `Asked in {n} applications` on both the Dashboard and the Apply queue: change `timesAsked` in `ui/src/lib/queue.ts` and its test.

### Claude's Discretion
- API shape. Either extend `GET /api/stats` with `this_week`/`last_week` and `avg_score`, or add an endpoint. Keep it consistent with UI-MAP gap note 1.
- Gaps endpoint naming, e.g. `GET /api/questions?all=1` or a new route.
- Refresh cadence (`usePoll`, as on other pages), exact wording, and how `lib/` splits the arrow/delta wording for `node --test`.
- Whether skipped counts appear in a tile. Only the four PLAN.md metrics are required; skipped may stay off the page.

### Deferred Ideas (OUT OF SCOPE)
None. The discussion stayed within phase scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

ROADMAP Phase 8 has "Requirements: TBD" and no numbered success criteria, only a goal. The planner should map plans to the goal's parts and D-01..D-15. Suggested IDs if REQUIREMENTS.md wants them: DASH-01 (status log + backfill + undo), DASH-02 (two-week stats + avg score + per source), DASH-03 (all-time profile gaps), DASH-04 (Dashboard page).

| ID | Description | Research Support |
|----|-------------|------------------|
| DASH-01 / D-01..D-03 | `status_events` written in the same transaction as each counted status change; undo deletes; one-time backfill | Pattern 1, "Every status write point" table, Pitfalls 1-4, verified probe |
| DASH-02 / D-04..D-06, D-11 | found/queued/applied/dismissed this week vs last week, per source, avg score of applied | Pattern 2 (`stats()` rewrite, `/api/stats` shape), Pitfalls 5-6 |
| DASH-03 / D-07..D-09, D-15 | All-time unanswered list, answered inline through the reused QuestionsBox | Pattern 3 (`list_unanswered(statuses)` + `?all=1`), Pitfalls 7-8 |
| DASH-04 / D-10..D-14 | `/dashboard` page: tiles, source table with `<progress>` bars, empty/loading/error states | Pattern 4 (`lib/dashboard.ts`, verified), Pitfalls 9-12, 08-UI-SPEC |
</phase_requirements>

## Summary

This phase adds no libraries and calls no outside services. The backend part is about 40 lines in `api/db.py` and 2 in `api/app.py`. Add a `status_events` table to `SCHEMA`. Write one row per change with `INSERT … SELECT id, status, status_changed_at FROM jobs WHERE id = ?`, inside the `with conn:` blocks of `set_status` (dismiss, queue, skip, applied) and of `fill_set` (only when `to == "applied"`). An undo deletes the latest event among the statuses it undoes, in the same transaction. A single `INSERT … SELECT … WHERE NOT EXISTS (SELECT 1 FROM status_events)` in `init_db` does the D-03 backfill, and running it again changes nothing. `stats()` becomes three `GROUP BY` queries that split a 14-day range at `datetime('now', '-7 days')`. `list_unanswered` gains one `statuses` parameter. `GET /api/questions?all=1` passes `db.STATUSES` to it. All of this was applied to a scratch copy and probed. Undo, internal fill statuses, `reset_fill`, the backfill (run twice) and the gaps changes all behave as D-01..D-07 say. The existing `test_api.py` goes from 71 passing to 68: the only failures are the three tests that read the old `/api/stats` shape, and those must be updated.

The UI part reuses what is already there. `usePoll` runs twice (stats and gaps, 30 s). `QuestionsBox` gets `heading`/`hint` props. `UndoToast` shows text only. `sourceLabel` names the job websites. Add one pure lib, `ui/src/lib/dashboard.ts` (`deltaLine`, `avgDelta`, `avgText`, `sourceRows`, `isEmpty`, plus the `Stats` type). It was written and passed 4/4 `node --test` cases this session. Add three small components (`pages/Dashboard.tsx`, `components/StatTiles.tsx`, `components/SourceTable.tsx`) and a `/* Dashboard */` CSS block.

Three things in the code differ from what the UI-SPEC assumes. **(a)** The class `.sources` already exists in `index.css` lines 204-207 (Settings' `SourceStatus` list, `display: grid`). A `<table class="sources">` would get grid layout and break, so the table needs another class: use `source-table`. **(b)** `section .hint { margin-top: var(--space-sm); }` (index.css:201) adds 8px above every delta line inside a tile, so add `.tile .hint { margin: 0; }`, as `.sources .hint` already does. **(c)** `QuestionsBox` already hard-codes `<h2 id="questions" tabIndex={-1}>` (Phase 7 deep link). Keep it. The two pages never render together and nothing links to `/dashboard#questions`, so an `id` prop isn't needed.

**Primary recommendation:** Extend `GET /api/stats` to `{days, this_week, last_week}`. Each week holds `found/queued/applied/dismissed` as the existing `{total, by_source}` shape plus `avg_score` (float or null). Add `GET /api/questions?all=1`. Log events through one `_log_status(conn, job_id)` helper called inside the existing transactions. In the backfill, count fill statuses as `queued`. Round the average in the UI. Rebuild `api/static` after every `ui/src` change, because once 07-07 lands that folder is committed and `test_ui_build_fresh` fails on a stale build.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Status-change log (write, undo delete, backfill) | Database / Storage (`db.py`, same transaction as the status UPDATE) | — | Must be atomic with the status write. The browser never sends events |
| Two-week counts, per-source split, avg score | API / Backend (`db.stats`, SQL `GROUP BY`) | — | Plain SQL counts (PLAN.md). Rolling windows use SQLite's own UTC `now` |
| All-time gaps + "answered" rule | API / Backend (`db.list_unanswered` + `core.find_answer`) | — | Same rule as the queue (D-07). The answers stay server-side |
| Saving an answer | API / Backend (`POST /api/questions`, unchanged) | Browser (QuestionsBox) | Also replans open tabs (06) |
| Delta wording, arrows, rounding, source sort/hide, empty rule | Browser / Client (`ui/src/lib/dashboard.ts`) | — | Pure functions, `node --test` (04.2 D-04/D-05) |
| Tiles, table, `<progress>` bars, page states | Browser / Client (React + CSS) | — | No chart library; native `<progress>` |
| Built UI delivery | Static (`api/static`, Vite build) | — | Committed after 07-07; must be rebuilt per UI change |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| stdlib `sqlite3` | Python 3.9.6, SQLite 3.51.0 (dev, measured) | New table, event writes, stats SQL | Locked stack (CLAUDE.md). Uses only `CASE`, `AVG`, `SUM(bool)`, a subquery `DELETE` and `INSERT … SELECT`, which work on any SQLite 3.x |
| Flask (installed) | 3.x | Two route edits | Locked stack |
| React 19 + Vite 8 + TypeScript 6 (installed) | per `ui/package.json` | Page and components | Locked stack |
| `node --test` with `--experimental-strip-types` | node 22.14.0 | `lib/dashboard.test.ts` | Existing `npm test` script |

### Supporting
| Item | Purpose | When to Use |
|------|---------|-------------|
| Native `<progress>` | Proportional bars (UI-SPEC), no inline style | Source table |
| Existing `usePoll`, `request`, `messageFor`, `UndoToast`, `QuestionsBox`, `sourceLabel` | Polling, errors, toast, answers, source names | Dashboard page |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Extending `/api/stats` | New `/api/dashboard` endpoint | The UI doesn't read `/api/stats` yet, so its shape can change freely. UI-MAP gap 1 says "small `db.stats` change". A second endpoint would duplicate it |
| `?all=1` on `/api/questions` | New `/api/gaps` route | One handler and one function. The smoke `faulty("questions", …)` wrapper then covers both pages without changes |
| `INSERT … SELECT … FROM jobs` for the event | `INSERT … VALUES (?, ?, datetime('now'))` | The SELECT copies the exact status and `status_changed_at` just written, so the two can never disagree |
| Rounding the average in the UI | `round()` in Python | Python's `round(72.5) == 72` (banker's rounding) but JS `Math.round(72.5) == 73`. Round in one place, the tested lib |
| Settings flag "backfilled" | `NOT EXISTS (SELECT 1 FROM status_events)` | D-03 locks the "empty" rule. One statement, nothing to keep in sync |

**Installation:** none. `api/requirements.txt` and `ui/package.json` are unchanged.

## Package Legitimacy Audit

No packages are added (no `pip install`, no `npm install`; CONTEXT bans new npm/pip packages and a chart library). Nothing to check with `gsd-tools query package-legitimacy`.

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 Jobs page swipe / Queue buttons          autofill worker thread             app start (import app)
        |  POST /api/jobs/<id>/<action>          |  db.fill_set(..., to)            |  db.init_db()
        v                                        v                                  v
  db.set_status(action) ------------------  db.fill_set ------------------  SCHEMA (+status_events)
   | one `with conn:` transaction            | one `with conn:`                  | backfill: INSERT…SELECT
   | UPDATE jobs (guarded)                   | UPDATE jobs (guarded)             |   WHERE NOT EXISTS events
   | rowcount==1?                            | rowcount==1 and to=='applied'?    v
   |   undo  -> DELETE latest event          |   yes -> _log_status          autofill.start(): reset_fill
   |   else  -> _log_status (INSERT)         |   no (queued/ready/needs_input)   (no event, D-01)
   v                                         v
            +---------------- SQLite: jobs, status_events, unanswered_jobs, answers ----------------+
                    |                                                          |
      GET /api/stats -> db.stats()                          GET /api/questions?all=1 -> db.list_unanswered(STATUSES)
      found: jobs.created_at; queued/dismissed/applied:      every job's unanswered_jobs links; find_answer per
      status_events JOIN jobs; split 14d at now-7d;          (question, options); drop answered; most-asked first
      avg_score of applied per window
                    |                                                          |
                    v  usePoll 30 s                                            v  usePoll 30 s
     Dashboard page: lib/dashboard.ts (deltaLine, avgDelta,        QuestionsBox(heading="Profile gaps", hint=…)
     sourceRows, isEmpty) -> StatTiles, SourceTable, empty note     -> POST /api/questions (unchanged; replans tabs)
                                                                    -> onSaved: toast + gaps refresh()
```

### Recommended Project Structure
```
api/
├── db.py              # SCHEMA + status_events; init_db backfill; _log_status; set_status/fill_set hooks; stats(); list_unanswered(statuses)
├── app.py             # questions_list reads ?all=1 (stats_get unchanged, returns the new shape)
├── test_api.py        # new event/backfill/stats/gaps tests; 3 stats tests updated
├── test_autofill.py   # event assertions added to test_fill_set_guard and test_startup_reset
└── test_ui_smoke.py   # FAULTS["stats"]; test_shell_navigation + test_queue_answer wording; new dashboard tests; seed_demo events
ui/src/
├── lib/dashboard.ts (+ .test.ts)   # Stats types + all dashboard wording (verified this session)
├── lib/queue.ts (+ .test.ts)       # timesAsked -> "Asked in" (D-15)
├── components/QuestionsBox.tsx     # heading?/hint? props, defaults = today's Queue strings
├── components/StatTiles.tsx        # <section> This week + <ul class="tiles">
├── components/SourceTable.tsx      # <section> By job website + <table class="source-table"> (NOT .sources)
├── pages/Dashboard.tsx             # two polls, page states, toast, empty note
├── App.tsx                         # /dashboard -> <Dashboard />
└── index.css                       # /* Dashboard */ block
api/static/                          # rebuilt by `npm --prefix ui run build` after every ui/src change
```

### Every status write point (read this session)

| Writer | File:line | Changes status to | Log an event? |
|--------|-----------|-------------------|---------------|
| `set_status` dismiss / queue | `api/db.py:325-329` | dismissed / queued | **INSERT** |
| `set_status` skip / applied | same | skipped / applied | **INSERT** |
| `set_status` undo (dismissed/queued → new; skipped → queued) | same, `api/db.py:320-323` | new / queued | **DELETE** latest event in `allowed` |
| `claim_job` | `api/db.py:351` | filling | no |
| `fill_set` to queued/ready/needs_input | `api/db.py:361-364` (callers `autofill.py:190, 317, 323, 340`) | internal | no |
| `fill_set` to applied | same (caller `autofill.py:537` `_apply`) | applied | **INSERT** |
| `reset_fill` (06 D-03) | `api/db.py:371-372` (caller `autofill.py:854`) | queued | no |

No other module writes `jobs.status`: a grep of `api/*.py` without tests found only these. Test helpers write it with raw SQL (`test_api.sql`, `test_ui_smoke.set_fill`); those writes don't log events, which is intended.

### Pattern 1: Event log inside the existing transactions (verified)
```python
# api/db.py — SCHEMA, before `settings`
CREATE TABLE IF NOT EXISTS status_events (
  id INTEGER PRIMARY KEY,
  job_id INTEGER NOT NULL,
  status TEXT NOT NULL,
  at TEXT NOT NULL DEFAULT (datetime('now'))
);

# init_db, just before seed_answers(conn)
        with conn:  # 08 D-03: once, while the log is empty; a mid-fill job counts as queued (reset_fill runs later, in autofill.start)
            conn.execute("INSERT INTO status_events (job_id, status, at) SELECT id,"
                         " CASE WHEN status IN ('filling', 'ready', 'needs_input') THEN 'queued' ELSE status END, status_changed_at"
                         " FROM jobs WHERE status IN ('queued', 'filling', 'ready', 'needs_input', 'dismissed', 'applied', 'skipped')"
                         " AND NOT EXISTS (SELECT 1 FROM status_events)")

# set_status: inside the existing `with conn:`, after `cur = conn.execute(UPDATE …)`
        if cur.rowcount == 1 and action == "undo":  # 08 D-02: the undone change never counts
            conn.execute("DELETE FROM status_events WHERE id = (SELECT id FROM status_events WHERE job_id = ? AND status IN (%s)"
                         " ORDER BY id DESC LIMIT 1)" % ",".join("?" * len(allowed)), (job_id,) + allowed)
        elif cur.rowcount == 1:
            _log_status(conn, job_id)

# fill_set: inside its `with conn:`, after the UPDATE
        if cur.rowcount == 1 and to == "applied":  # 08 D-01: the worker's queued/ready/needs_input are not events
            _log_status(conn, job_id)


def _log_status(conn, job_id: int) -> None:
    """08 D-01: one status_events row with the status and time just written to jobs; the caller holds the transaction."""
    conn.execute("INSERT INTO status_events (job_id, status, at) SELECT id, status, status_changed_at FROM jobs WHERE id = ?",
                 (job_id,))
```
Why `status IN allowed` is the right undo target: for undo, `allowed` is `("dismissed", "queued")` or `("skipped",)` (`api/db.py:312, 323`). Every earlier undo already deleted its own event, so the newest event in `allowed` for this job is the one being undone. Probe: dismiss then undo leaves `[]`. Queue, skip, undo leaves `[(b,'queued')]`. A second undo leaves `[]`. A refused undo (409 on an applied job) deletes nothing.

Also update the `unanswered_jobs` ponytail comment (`api/db.py:59-60`). It suggests pruning rows "for jobs that later leave the queue", but after D-07 those rows are what the Dashboard reads, so they must never be pruned. Remove the `stats()` ponytail comment (`api/db.py:214-215`); the events table resolves it.

### Pattern 2: Two rolling weeks in one pass per metric (verified)
```python
STAT_STATUSES = ("queued", "dismissed", "applied")  # 08: skipped is logged but not shown
WEEK = "datetime('now', '-7 days')"


def stats(conn) -> dict:
    """08 D-04: this week is the last 7 days, last week the 7 before. Found counts jobs.created_at; the rest count
    status_events (D-01), so a job queued then applied counts in both."""
    def split(sql, *args):
        weeks = ({"total": 0, "by_source": {}}, {"total": 0, "by_source": {}})
        for source, *counts in conn.execute(sql % (WEEK, WEEK), args):
            for m, n in zip(weeks, counts):
                if n:
                    m["by_source"][source] = n
                    m["total"] += n
        return weeks

    this, last = {}, {}
    this["found"], last["found"] = split("SELECT source, SUM(created_at >= %s), SUM(created_at < %s) FROM jobs"
                                         " WHERE created_at >= datetime('now', '-14 days') GROUP BY source")
    for status in STAT_STATUSES:
        this[status], last[status] = split("SELECT j.source, SUM(e.at >= %s), SUM(e.at < %s) FROM status_events e"
                                           " JOIN jobs j ON j.id = e.job_id WHERE e.status = ?"
                                           " AND e.at >= datetime('now', '-14 days') GROUP BY j.source", status)
    this["avg_score"], last["avg_score"] = conn.execute(
        "SELECT AVG(CASE WHEN e.at >= %s THEN j.score END), AVG(CASE WHEN e.at < %s THEN j.score END)"
        " FROM status_events e JOIN jobs j ON j.id = e.job_id"
        " WHERE e.status = 'applied' AND e.at >= datetime('now', '-14 days')" % (WEEK, WEEK)).fetchone()
    return {"days": 7, "this_week": this, "last_week": last}
```
Real response from the probe:
`{"days": 7, "this_week": {"found": {"total": 3, "by_source": {"reed": 3}}, "queued": {"total": 1, "by_source": {"reed": 1}}, "applied": {...}, "dismissed": {"total": 0, "by_source": {}}, "avg_score": 52.0}, "last_week": {..., "avg_score": 53.0}}`. `avg_score` is `null` when nothing was applied in that window. `by_source` leaves out zero counts, as the old `metric()` did (`empty_metric()` in `test_api.py:320-321` relies on that). There is no upper bound for this week, so an event written in the current second still counts. Last week is `[now-14d, now-7d)` and this week is `[now-7d, ∞)`, so no event is counted twice.

### Pattern 3: All-time gaps = one parameter (verified)
```python
def list_unanswered(conn, statuses: Tuple[str, ...] = QUEUE_STATUSES) -> List[dict]:
    ...  # body unchanged except: " AND j.status IN (%s)" % ",".join("?" * len(statuses)), statuses
    # ponytail recommendation (measured below): memo find_answer per (question, options) inside the loop

# api/app.py questions_list
    # 08 D-07: ?all=1 is every job ever asked (Dashboard profile gaps); the Apply queue keeps the open-queue list
    return jsonify(db.list_unanswered(get_db(), db.STATUSES if request.args.get("all") == "1" else db.QUEUE_STATUSES))
```
`db.STATUSES` lists all 8 statuses, so `?all=1` covers every job, including one undone back to `new` after it was asked. Probe: a question linked to queued, applied and dismissed jobs gives queue list `times_seen: 1` and `?all=1` `times_seen: 3`. Saving an answer drops it from `?all=1`.

**Measured cost:** 1000 links (100 applied jobs × 10 questions, 60 distinct) against 46 saved answers took **0.80-0.87 s** per call, all of it in `difflib` inside `core.find_answer`. There were only **120 distinct (question, options) pairs** for 1000 calls. A per-call dict memo, `memo.setdefault((r["question"], r["options"]), …)` or an explicit `if key not in memo`, cuts the work about 8x. Recommend it. The list only grows and the Dashboard polls it every 30 s. The queue list benefits too.

### Pattern 4: All wording in `lib/dashboard.ts` (verified: 4/4 `node --test`)
```ts
import { sourceLabel } from './jobText.ts'

export type Metric = { total: number; by_source: Record<string, number> }
export type Week = { found: Metric; queued: Metric; applied: Metric; dismissed: Metric; avg_score: number | null }
export type Stats = { days: number; this_week: Week; last_week: Week }
export type Delta = { glyph: '' | '↑' | '↓'; word: '' | 'Up' | 'Down'; text: string }
export type SourceRow = { source: string; label: string; found: number; applied: number }

export const COUNTS = ['found', 'queued', 'applied', 'dismissed'] as const

// The glyph is aria-hidden and the word visually hidden, so the line reads "Up 3 from 12 last week" (08-UI-SPEC).
export function deltaLine(now: number, before: number): Delta {
  if (now === before) return { glyph: '', word: '', text: 'Same as last week' }
  const up = now > before
  return { glyph: up ? '↑' : '↓', word: up ? 'Up' : 'Down', text: `${Math.abs(now - before)} from ${before} last week` }
}

export const avgText = (n: number | null) => (n === null ? '—' : String(Math.round(n)))

export function avgDelta(now: number | null, before: number | null): Delta {
  const none = (text: string): Delta => ({ glyph: '', word: '', text })
  if (now === null && before === null) return none('No applications yet')
  if (before === null) return none('Nothing applied last week')
  if (now === null) return none(`Last week: ${Math.round(before)}`)
  return deltaLine(Math.round(now), Math.round(before))
}

// Every source with activity in either week (D-11 hides zero-in-both); found desc, applied desc, label asc.
export function sourceRows(s: Stats): { rows: SourceRow[]; max: number } {
  const names = new Set<string>()
  for (const w of [s.this_week, s.last_week]) for (const m of [w.found, w.applied]) for (const [k, n] of Object.entries(m.by_source)) if (n > 0) names.add(k)
  const rows = [...names].map((source) => ({
    source,
    label: sourceLabel(source),
    found: s.this_week.found.by_source[source] ?? 0,
    applied: s.this_week.applied.by_source[source] ?? 0,
  }))
  rows.sort((a, b) => b.found - a.found || b.applied - a.applied || a.label.localeCompare(b.label))
  return { rows, max: Math.max(1, ...rows.map((r) => r.found)) }
}

export const isEmpty = (s: Stats) => COUNTS.every((k) => s.this_week[k].total === 0 && s.last_week[k].total === 0)
```
Rendering a delta line (tile): `<p className="hint">{d.glyph && <><span aria-hidden="true">{d.glyph} </span><span className="visually-hidden">{d.word} </span></>}{d.text}</p>`. Visible text is `↑ 3 from 12 last week` and the spoken text is `Up 3 from 12 last week`, as the UI-SPEC says. Tile 5: `<p className="tile-num">{avg === null ? <><span aria-hidden="true">—</span><span className="visually-hidden">No applied jobs</span></> : avgText(avg)}</p>`. The `Stats` type goes in the lib, following how `Question`/`QueueJob` live in `lib/queue.ts`.

### Pattern 5: Dashboard page wiring
- `const stats = usePoll<Stats>('/api/stats')` and `const gaps = usePoll<Question[]>('/api/questions?all=1')`, both at the default 30 s. They are independent, so one failing never blanks the other (the same rule as `Queue.tsx:16-17`).
- `<h1 tabIndex={-1}>Dashboard</h1>` renders in **every** state, including loading. `App.tsx:65` focuses `main h1` after a route change, and `QuestionsBox` falls back to it.
- Toast: `const [toast, setToast] = useState<{ key: number; text: string } | null>(null)`, `const closeToast = useCallback(() => setToast(null), [])`, and `<div className="toast-region" role="status" aria-live="polite">{toast && <UndoToast key={toast.key} text={toast.text} onClose={closeToast} />}</div>`. A new `key` on each save restarts the 5 s, the same as `useJobActions.notify` (`useJobActions.ts:55-57`).
- `QuestionsBox` stays at a stable position with no changing `key`, rendered as `{gaps.data && gaps.data.length > 0 && <QuestionsBox heading="Profile gaps" hint="…" questions={gaps.data} onSaved={() => { setToast({ key: Date.now(), text: 'Saved your answer. Job Helper will use it from now on.' }); gaps.refresh() }} />}`.
- `App.tsx`: replace lines 113-115 (the `/dashboard` Placeholder) with `{path === '/dashboard' && <Dashboard />}`. `Placeholder` stays for the 404.

### Anti-Patterns to Avoid
- **Logging from the route or from autofill:** the event must be written in the same `with conn:` as the guarded UPDATE in `db.py`. Otherwise a lost race (rowcount 0) or a crash between the two writes leaves the counts wrong.
- **Pre-reading the status outside the transaction to pick the undo target:** on Python 3.9, sqlite3 starts the implicit transaction at the first DML, not at a SELECT. Use the `status IN allowed` subquery after the UPDATE.
- **`datetime.now().isoformat()` or Python timestamps in `at`:** see Pitfall 5.
- **Reusing `.sources` for the table:** see Pitfall 9.
- **Colour on delta lines:** the UI-SPEC forbids it; `--muted` only.
- **A second toast component, a chart library, inline `style` for bars:** all forbidden (UI-SPEC, 04.2).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Bars | div widths via inline style, SVG | `<progress max value aria-hidden>` | No inline styles (04.2). Native, scales by itself |
| Polling, visibility pause, stale data | new hook | `usePoll` (`ui/src/usePoll.ts:6`) | Already keeps the last data on failure |
| Answer UI | new form | `QuestionsBox` + props (D-08) | Drafts, choices, paging, focus already tested |
| Toast | new component | `UndoToast` with no `onUndo` | One toast slot per page (06) |
| Source names | new map | `sourceLabel` (`ui/src/lib/jobText.ts:12`) | Same wording as `via {Source}` |
| "Answered" rule | new matching | `core.find_answer` through `list_unanswered` | D-07 locks the same rule |
| Rolling-window maths in Python | `datetime` arithmetic | SQLite `datetime('now', '-7 days')` | Same clock and format as the stored values |
| Migrations framework | version table | `CREATE TABLE IF NOT EXISTS` + one `NOT EXISTS` backfill | Project pattern (no migrations) |

**Key insight:** each of the three backend features is a small change to a function that already exists. Every hard part (transactions, matching, polling, drafts) is already solved in this repo.

## Runtime State Inventory

This phase includes a one-time data migration (D-03 backfill), so the categories are answered explicitly.

| Category | Items Found | Action Required |
|----------|-------------|-----------------|
| Stored data | The person's `api/data/jobhelper.db` (path from `db.db_path()`, `api/db.py:75-76`) has no `status_events` table. On the first start after upgrade, `init_db` creates it and backfills one row per counted job | Code only (runs by itself on start). Nothing manual |
| Live service config | None. No external service holds status data (verified: the app has no hosted backend) | none |
| OS-registered state | None. Start.bat / Start.command launch `api/app.py` and register nothing that names statuses | none |
| Secrets/env vars | None touched. `JOBHELPER_DB` is unchanged | none |
| Build artifacts | `api/static/` (Vite output, `ui/vite.config.ts` `build: { outDir: '../api/static', emptyOutDir: true }`) is stale after any `ui/src` change. Once 07-07 runs it is tracked in git and `api/test_setup.py test_ui_build_fresh` compares it byte for byte | `npm --prefix ui run build` in every UI task, and stage `api/static` in the same commit |

## Common Pitfalls

### Pitfall 1: Logging internal fill statuses or the startup reset
**What goes wrong:** "Added to queue" counts a job again each time its tab closes (`fill_set(…, "queued")` from `_requeue`/`_unclaim`) or each time the app starts (`reset_fill`).
**How to avoid:** log in `fill_set` only when `to == "applied"`. Leave `claim_job` and `reset_fill` unchanged. **Test:** in `test_fill_set_guard`, assert no event after ready/needs_input/queued and exactly one after applied. In `test_startup_reset`, assert `reset_fill` adds none.

### Pitfall 2: Backfill misses jobs that were mid-fill when the old app closed
**What goes wrong:** `init_db` runs at import (`api/app.py:37`), **before** `autofill.start()` → `reset_fill` (`autofill.py:854`). Jobs saved as `filling/ready/needs_input` are skipped by a backfill that only takes queued, dismissed, applied and skipped. Then they become `queued` with no queued event.
**How to avoid:** the backfill maps the fill statuses to `queued` (Pattern 1). That keeps D-03's intent, "day-one numbers match today's `db.stats`", because after `reset_fill` today's stats would count those jobs as queued. Verified: one job in each of the 8 statuses gives 7 events, fill statuses as `queued`, `at` equal to `status_changed_at`, and a second `init_db` adds nothing.

### Pitfall 3: Backfill re-runs whenever the table is empty
**What goes wrong:** the "only when empty" rule (D-03) re-runs on any start where every event has been undone, and on every `init_db()` call in tests on a DB whose statuses were set by raw SQL.
**Why it's fine:** with an empty table it rebuilds the events from current statuses, so nothing is counted twice. **Watch in tests:** a test that sets statuses with SQL and then calls `db.init_db()` again (`test_api.py` old-DB test style) gets backfilled events. Assert with that in mind.

### Pitfall 4: `test_skip_applied_undo` and the two stats tests break
**What goes wrong:** `test_api.py:288` `assert c.get("/api/stats").get_json()["applied"]["total"] == 1`, `test_stats_found_window` (324-331) and `test_stats_status_counts` (334-343) read the old top-level shape (measured: `KeyError` on the patched copy; the other 68 tests pass). Line 288 also changes in meaning: the loop resets the status with raw SQL and marks the **same** job applied 4 times through the API, so there are now 4 applied events.
**How to avoid:** rewrite these three tests for `this_week`/`last_week`. In `test_stats_status_counts`, raw `UPDATE … status = 'applied'` no longer counts, so use the API or insert an event. Move a row into last week with `UPDATE status_events SET at = datetime('now', '-8 days') WHERE job_id = ?`.

### Pitfall 5: Timestamp format and timezone
**What goes wrong:** `at` is compared as text. `datetime('now')` gives `2026-12-06 14:50:10` (UTC, space separator, measured). An ISO value with `T` sorts after the space (probe: `'2026-12-06T00:00:00' >= '2026-12-06 23:00:00'` is `1`), so it would land in the wrong window.
**How to avoid:** write `at` only by copying `status_changed_at` (`_log_status`) or from SQLite `datetime('now')`. Timezone doesn't matter: both windows roll in 168-hour steps against SQLite's UTC `now`, with no calendar-day boundary, so local time never enters. Tests must use the same format (`'2026-12-01 10:00:00'` or `datetime('now', '-8 days')`).

### Pitfall 6: Double counting and undo across windows
**What goes wrong (feared):** an event counted in both weeks, or an undo that removes last week's number.
**Facts:** windows are half-open with one shared cut, so an event is in exactly one week (probe: an event exactly at `now-7d` counted once, in this week). Undo is only offered in the 5 s toast (`useJobActions.ts:90`), so in practice it hits an event seconds old. Through the raw API, D-02 deletes the event whichever week it is in, so the mis-click never counts. `applied` can't be undone (`TRANSITIONS`, `api/db.py:312`), so a job has at most one applied event and `AVG(j.score)` has one entry per job.

### Pitfall 7: All-time gaps can keep a question listed forever
**What goes wrong:** the D-07 rule is per link. If two jobs asked the same question with incompatible option sets (test example: `["Yes","No"]` vs `["Tier 2 visa","Skilled Worker visa"]`, `test_api.py:1088-1096`), one saved answer can't map onto both. On the queue the old job eventually leaves. On the all-time list it never does.
**How to avoid:** keep the rule (it is locked) and add a `# ponytail:` comment naming the ceiling. The upgrade path would be to treat links from finished jobs as answered when any text answer exists. That case is rare and needs no fix now.

### Pitfall 8: Smoke and unit wording for D-15
**What goes wrong:** `test_ui_smoke.py:1992` `"Asked on 2 applications"` and `:1996` `"Asked on 1 application"`, and `queue.test.ts:73-74`, still expect "on".
**How to avoid:** change `queue.ts:56` to `Asked in`, and update those three places in the same task.

### Pitfall 9: `.sources` class collision
**What goes wrong:** `index.css:204` `.sources { margin: 0 0 var(--space-md); padding: 0; list-style: none; display: grid; gap: var(--space-md); }` (Settings `SourceStatus.tsx:53` `<ul className="sources">`). Applied to a `<table>` it turns the table into a grid, and header/cell alignment breaks.
**How to avoid:** use `.source-table` (and `.source-table th/td/.bar`). This is a deviation from the UI-SPEC class name only, with the same visual contract.

### Pitfall 10: `section .hint` margin inside tiles
**What goes wrong:** `index.css:201` `section .hint { margin-top: var(--space-sm); }` applies to every tile delta line and the source-table hint, which breaks the UI-SPEC's `xs` rhythm.
**How to avoid:** `.tile .hint { margin: 0; }` (precedent `.sources .hint { margin: 0; }` at :207 and `.step-body .hint` at :452). Use `.tile { display: grid; gap: var(--space-xs); align-content: start }`, and `.tile p { margin: 0 }`.

### Pitfall 11: Smoke test still expects the placeholder
**What goes wrong:** `test_shell_navigation` (`test_ui_smoke.py:199-205`) asserts `"This page is not built yet. It will arrive in a later update."` on `/dashboard`.
**How to avoid:** assert the `Dashboard` h1 is focused and `This week` heading visible instead. Add `"stats": False` to `FAULTS` (:41) and to the `fresh()` reset (:140), and `db.stats = faulty("stats", db.stats)` next to :79. The route calls `db.stats(get_db())` through the module attribute (`api/app.py:118`), so the patch takes effect. The existing `poll_questions` helper matches `url.endswith("/api/questions")`; the Dashboard poll is `/api/questions?all=1`, so add a matching helper.

### Pitfall 12: Stale `api/static`
**What goes wrong:** smoke tests serve `api/static`, so a stale build tests old code. After 07-07, `test_ui_build_fresh` fails with "api/static is stale: run npm --prefix ui run build and commit api/static".
**How to avoid:** every task that edits `ui/src` ends with `npm --prefix ui run build` and stages `api/static` in the same commit. Today (this session) `git check-ignore api/static/index.html` succeeds: 07-07 hasn't run and `api/static` is still ignored. If Phase 8 executes before 07-07, the build is still needed for the smoke test but there is nothing to stage. Two UI plans in the same wave would both rewrite the hashed assets, so make UI plans sequential.

## Code Examples

### CSS (append `/* Dashboard */`; tokens only)
```css
/* Dashboard */
.tiles { display: grid; grid-template-columns: repeat(2, 1fr); gap: var(--space-sm); margin: var(--space-md) 0 0; padding: 0; list-style: none; align-items: start; }
.tiles > li:last-child { grid-column: 1 / -1; }
@media (min-width: 640px) { .tiles { grid-template-columns: repeat(5, 1fr); } .tiles > li:last-child { grid-column: auto; } }
.tile { box-sizing: border-box; min-width: 0; display: grid; gap: var(--space-xs); padding: var(--space-md) var(--space-sm); background: var(--bg); border: 1px solid var(--border); border-radius: var(--radius-md); overflow-wrap: anywhere; }
.tile p, .tile .hint { margin: 0; }
.tile-label { font-size: var(--fs-label); font-weight: var(--fw-semibold); }
.tile-num { font-size: var(--fs-display); font-weight: var(--fw-semibold); line-height: 1.2; }
.source-table { width: 100%; border-collapse: collapse; table-layout: fixed; margin-top: var(--space-md); }
.source-table th, .source-table td { padding: var(--space-md) var(--space-sm); text-align: left; vertical-align: top; overflow-wrap: anywhere; }
.source-table thead th { font-size: var(--fs-label); font-weight: var(--fw-semibold); }
.source-table tbody th { font-weight: var(--fw-regular); }
.source-table tbody tr:not(:last-child) { border-bottom: 1px solid var(--border); }
.source-table .col-found { width: 40%; } .source-table .col-applied { width: 64px; }
.bar { appearance: none; display: block; width: 100%; height: var(--space-sm); margin-top: var(--space-xs); border: 0; border-radius: var(--radius-sm); background: var(--border); overflow: hidden; }
.bar::-webkit-progress-bar { background: var(--border); }
.bar::-webkit-progress-value, .bar::-moz-progress-bar { background: var(--muted); border-radius: var(--radius-sm); }
```
Write the two pseudo-element fills as **separate** rules in the real file. A browser drops a whole selector list when it doesn't recognise one vendor pseudo-element in it, so a combined `::-webkit-progress-value, ::-moz-progress-bar` rule never applies in Chrome or Firefox. Column widths: put `<col className="col-found">` etc. in a `<colgroup>`, or set classes on the `<th scope="col">`; with `table-layout: fixed` the first row's widths are used. Both avoid inline styles.

### QuestionsBox props (defaults keep the Queue unchanged)
```tsx
const QUEUE_HEADING = 'Questions to answer'
const QUEUE_HINT = 'Application forms asked these and Job Helper had no saved answer. Answer once and it fills every open form that asks, and uses your answer next time.'
export default function QuestionsBox({ questions, onSaved, heading = QUEUE_HEADING, hint = QUEUE_HINT }:
  { questions: Question[]; onSaved: (question: string) => void; heading?: string; hint?: string }) {
  …
  <h2 id="questions" tabIndex={-1}>{heading} ({open.length})</h2>
  <p className="hint">{hint}</p>
```

### Test seeds for the smoke dashboard test
```python
def backdate(job_id, days):  # an event (and the job's found date) into an earlier window
    conn = db.connect()
    try:
        with conn:
            conn.execute("UPDATE status_events SET at = datetime('now', ?) WHERE job_id = ?", ("-%d days" % days, job_id))
            conn.execute("UPDATE jobs SET created_at = datetime('now', ?) WHERE id = ?", ("-%d days" % days, job_id))
    finally:
        conn.close()
```
Use the existing `named`, `queue_jobs`/`change_status` (real `db.set_status`, so events are written) and `ask`. Also seed a few events in `seed_demo` (`--serve`) so the human check sees a populated Dashboard.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `stats()` counts the current `status` (`api/db.py:214-215` ponytail) | Counts `status_events` | Phase 8 | "Added to queue" keeps counting after apply/skip; undo removes a mis-click |
| Flat `/api/stats` with one 7-day window | `{days, this_week, last_week}` with `avg_score` | Phase 8 | No UI consumer yet; three Python tests change |
| `Asked on N applications` | `Asked in N applications` | D-15 | Queue wording changes too |

**Deprecated/outdated:** the `unanswered_jobs` "prune them if the table ever matters" ponytail note (`api/db.py:59-60`). After D-07, pruning would delete profile gaps.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Mapping fill statuses to `queued` in the backfill is within D-03's intent ("match what today's db.stats shows" after reset_fill) | Pitfall 2 | Day-one "Added to queue" is a few higher than a literal reading of D-03; reversible by editing one CASE |
| A2 | The Windows Python 3.12 build ships an SQLite new enough for the SQL used (all features predate SQLite 3.24, already required by existing `ON CONFLICT DO UPDATE`) | Standard Stack | Effectively none; the existing code already needs a newer SQLite |
| A3 | `<progress>` styling with `::-webkit-progress-*` / `::-moz-progress-bar` renders the same in Edge, Chrome and Firefox on Windows | Code Examples | Bar looks native-styled; the number beside it still carries the meaning. Covered by the human check |
| A4 | Rows in `unanswered_jobs` for a job undone back to `new` count as "applications" in the all-time list | Pattern 3 | "Asked in N" is off by one in a rare undo-after-fill case |

## Open Questions (RESOLVED)

1. **API shape (discretion).**
   - RESOLVED: extend `GET /api/stats` to `{"days": 7, "this_week": Week, "last_week": Week}` where `Week = {found, queued, applied, dismissed: {total, by_source}, avg_score: float|null}`. Skipped is not returned (UI-SPEC: "fields and no more"). Matches UI-MAP gap 1 ("small db.stats change").
2. **Gaps route naming (discretion).**
   - RESOLVED: `GET /api/questions?all=1` → `db.list_unanswered(conn, db.STATUSES)`. Any other value or no value gives today's queue list. `POST /api/questions` is unchanged.
3. **Backfill and mid-fill jobs (not covered by D-03 wording).**
   - RESOLVED: map `filling/ready/needs_input` to `queued` in the backfill (A1). Flag to the user at plan-check only if they want the literal reading.
4. **Skipped tile (discretion).**
   - RESOLVED: not shown and not in the API response. Skips are still logged (needed for D-02 skip-undo), so a sixth tile later is a one-line change.
5. **QuestionsBox `id` (UI-SPEC open item 1).**
   - RESOLVED: no `id` prop. `id="questions"` stays inside the box. Queue and Dashboard never render together, and Setup links only to `/queue#questions` (`setup_state`/`setupSteps`).
6. **Where the average is rounded.**
   - RESOLVED: in the UI (`avgText`/`avgDelta`, `Math.round`). The API returns the raw `AVG`. This avoids Python banker's rounding.
7. **Refresh cadence (discretion).**
   - RESOLVED: `usePoll` default 30 s for both polls. They also refetch on tab visibility and on mount (UI-SPEC open item 9).
8. **Stuck gaps with incompatible option sets (Pitfall 7).**
   - RESOLVED: keep the locked D-07 rule and add a `# ponytail:` note with the upgrade path.
9. **Setup link (UI-SPEC open item 3).**
   - RESOLVED: `/setup` exists (Phase 7 plans 01-06 are committed), so keep `Go to Setup`.
10. **Ordering with 07-07.**
    - RESOLVED: Phase 8 depends on Phase 7, so run 07-07 first. Every Phase 8 UI task rebuilds `api/static` and commits it with the source (Pitfall 12).

No item needs the user before planning.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python `.venv` | backend + tests | ✓ | 3.9.6 | — |
| SQLite (bundled with Python) | event table, stats | ✓ | 3.51.0 | — |
| Node / npm | `npm test`, `npm run build`, lint | ✓ | node 22.14.0 | — |
| Google Chrome | `api/test_ui_smoke.py` | ✓ | `/Applications/Google Chrome.app` | Edge (not installed here) |
| Windows PC | human check of `<progress>` styling in Edge | ✗ here | — | Part of the end-of-phase human check |

**Missing dependencies with no fallback:** none.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Plain-script Python tests (`def test_*`, runner in `__main__`, prints `ok: N tests`); `node --test` for `ui/src/lib`; Playwright smoke through installed Chrome/Edge |
| Config file | none (`ui/package.json` `"test": "node --experimental-strip-types --disable-warning=ExperimentalWarning --test \"src/**/*.test.ts\""`) |
| Quick run command | `.venv/bin/python api/test_api.py && npm --prefix ui test` |
| Full suite command | `for t in api core watcher gmail details setup autofill; do .venv/bin/python api/test_$t.py \|\| break; done; npm --prefix ui test && npm --prefix ui run lint && npm --prefix ui run build && .venv/bin/python api/test_ui_smoke.py` |

Baselines measured this session: `test_api.py` **ok: 71 tests** (1.6 s); `npm --prefix ui test` **121 pass / 0 fail**; lint: 2 existing warnings in `App.tsx` (`set-state-in-effect`), no errors. `test_autofill.py` **ok: 74 tests** (about 118 s, live browser). On the patched scratch copy: `test_api` 68/71 (the 3 expected stats tests fail), `test_autofill` 74/74 (one earlier run timed out in a `ticks` wait and the rerun passed, so that test is timing-flaky and unrelated), `test_core` 82/82, `test_details` 55/55, `test_watcher` 20/20.

### Phase Requirements → Test Map
| Req | Behavior | Test Type | Automated Command | File Exists? |
|-----|----------|-----------|-------------------|-------------|
| D-01 | dismiss/queue/skip/applied via API each add one event with the job's status and `status_changed_at`; a refused change (409) adds none | unit (Flask client, temp DB) | `.venv/bin/python api/test_api.py` (`test_status_events_logged`) | ❌ new test |
| D-01 | `claim_job`, `fill_set` queued/ready/needs_input and `reset_fill` add none; `fill_set` applied adds one | unit | `.venv/bin/python api/test_autofill.py` (extend `test_fill_set_guard`, `test_startup_reset`) | ✅ extend |
| D-02 | dismiss+undo, queue+undo, skip+undo leave no event for the undone status; skip+undo keeps the queued event | unit | `test_api.py` (`test_status_events_undo`) | ❌ new |
| D-03 | old DB without the table: `init_db` twice gives one event per counted job (fill statuses as queued) at `status_changed_at`; non-empty table not re-backfilled | unit | `test_api.py` (`test_status_events_backfill`) | ❌ new |
| D-04/D-05 | this week vs last week split at now-7d; an event at the boundary counts once; 15-day-old rows excluded | unit | `test_api.py` (rewrite `test_stats_found_window`, `test_stats_status_counts`; new `test_stats_two_weeks`) | ✅ rewrite |
| D-06 | `avg_score` averages applied jobs' scores per window; `null` when none | unit | `test_api.py` (`test_stats_two_weeks`) | ❌ new |
| D-11 (data) | `by_source` per week omits zero sources | unit | same | ❌ new |
| D-07 | `?all=1` includes applied/skipped/dismissed/queued/new jobs' questions with `times_seen` = distinct jobs; answered drop off; plain `/api/questions` unchanged | unit | `test_api.py` (`test_questions_all`) | ❌ new |
| D-10/D-11/D-14 (wording) | `deltaLine`, `avgDelta`, `avgText`, `sourceRows` (hide, sort, max ≥ 1), `isEmpty` | unit | `npm --prefix ui test` (`lib/dashboard.test.ts`) | ❌ new (draft verified this session) |
| D-15 | `timesAsked(1) === 'Asked in 1 application'`, `(3)` plural | unit | `npm --prefix ui test` (`lib/queue.test.ts`) | ✅ update |
| D-08 | Queue still shows `Questions to answer (n)` and its hint; Dashboard shows `Profile gaps (n)` and its hint | smoke | `.venv/bin/python api/test_ui_smoke.py test_queue_answer test_dashboard_gaps` | ✅ update / ❌ new |
| D-09 | more than 5 gaps show 5 + `Show 5 more questions`; heading count is the true total | smoke | `test_dashboard_gaps` | ❌ new |
| D-10/D-11/D-12 | five tiles in order with numbers and delta lines; source table sorted with bars; order tiles, table, gaps | smoke | `test_dashboard_page` | ❌ new |
| D-13/D-14 | fresh DB: tiles 0, `Same as last week`, `—` + `No applications yet`, note `No jobs found in the last 2 weeks.` with Setup/Settings links; no table | smoke | `test_dashboard_empty` | ❌ new |
| UI-SPEC states | first-load error + `Try loading again`; stale banner after a later failure (`FAULTS["stats"]`); gaps error leaves stats intact | smoke | `test_dashboard_errors` | ❌ new |
| UI-SPEC layout | 320 px: no horizontal scroll, 2×2 + full-width fifth tile, long source name wraps | smoke | `test_dashboard_layout_320` | ❌ new |
| Nav | `/dashboard` h1 focused, placeholder gone | smoke | `test_shell_navigation` | ✅ update |
| Build | `api/static` matches `ui/src` | unit | `.venv/bin/python api/test_setup.py test_ui_build_fresh` (after 07-07) | ✅ after 07-07 |
| Visual | Edge/Chrome/Firefox on Windows: bar fill colour, dark mode, keyboard-only | manual | end-of-phase human check | — |

### Sampling Rate
- **Per task commit:** `.venv/bin/python api/test_api.py` (backend) or `npm --prefix ui test` (lib), each under 5 s
- **Per wave merge:** all Python test files + `npm --prefix ui test` + `npm --prefix ui run lint` + `npm --prefix ui run build` + the smoke tests named above
- **Phase gate:** full suite green including the whole `api/test_ui_smoke.py` and `test_ui_build_fresh`, then the human check (`--serve` demo with seeded events)

### Wave 0 Gaps
- [ ] `ui/src/lib/dashboard.test.ts` (with `dashboard.ts`)
- [ ] New tests in `api/test_api.py` (events, undo, backfill, two-week stats, `?all=1`); three stats tests rewritten
- [ ] `api/test_ui_smoke.py`: `FAULTS["stats"]` + `faulty` wrapper + `fresh()` reset; a `?all=1` poll helper; `backdate` helper
- No framework install needed.

### Suggested plan split (for the planner)
1. **Backend** (wave 1): Patterns 1-3 + memo, Python tests. No UI files.
2. **UI groundwork** (wave 1, parallel with plan 1): `lib/dashboard.ts` + test, `timesAsked` + test + smoke wording, `QuestionsBox` props, rebuild `api/static`.
3. **Dashboard page** (wave 2, depends on 1 and 2): `Dashboard.tsx`, `StatTiles.tsx`, `SourceTable.tsx`, CSS, `App.tsx`, smoke tests, `seed_demo` events, rebuild `api/static`, human check.

## Security Domain

### Applicable ASVS Categories (L1)

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (local single-user) | — |
| V3 Session Management | no | — |
| V4 Access Control | yes (local) | Existing `local_only` `before_request` rejects non-loopback Host/Origin on every `/api/` route (`api/app.py:40-49`); the changed routes inherit it |
| V5 Input Validation | yes | `?all` compared to the literal `"1"`; status tuples are code constants; SQL is built with `%` from constants only (`WEEK`, placeholder counts) and every value is bound with `?`. `POST /api/questions` validation unchanged (`check_answer_body`, `answer_block_reason`) |
| V6 Cryptography | no | — |
| V7 Errors/Logging | yes | Existing handlers return `{"error": …}` 4xx/5xx; no new error paths |
| V8 Data protection | yes | The new endpoints return counts, source names, scores and question text only; no keys, no answers |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| SQL injection via query string | Tampering | No request value reaches SQL text; `statuses` chosen from constants |
| DNS rebinding / cross-site reads of stats | Information disclosure | `local_only` Host + Origin check |
| XSS via scraped question text or source names | Tampering | React text rendering (no `dangerouslySetInnerHTML`); `sourceLabel` returns text |
| Partial write (status changed, event lost) | Tampering / integrity | Event written in the same `with conn:` transaction as the guarded UPDATE |
| Poll-driven CPU growth (all-time list) | Denial of service (self) | `find_answer` memo per (question, options); 30 s poll; paused when the tab is hidden |

## Sources

### Primary (HIGH confidence, read or run in this session)
- `api/db.py` (whole file), `api/app.py` (whole file), `api/autofill.py` (186-191, 314-341, 534-539, 850-856), `api/core.py` `find_answer` (452-467) and `normalise` (14-15)
- `ui/src/App.tsx`, `components/QuestionsBox.tsx`, `components/UndoToast.tsx`, `pages/Queue.tsx`, `lib/queue.ts`, `lib/queue.test.ts`, `lib/jobText.ts`, `lib/errors.ts`, `usePoll.ts`, `api.ts`, `router.ts`, `index.css` (1-24, 97-135, 195-215, 400-467), `ui/package.json`, `ui/vite.config.ts`, `.gitignore`
- `api/test_api.py` (1-112, 223-344, 990-1100), `api/test_autofill.py` (465-500), `api/test_ui_smoke.py` (1-215, 1147-1160, 1723-1760, 1949-2060, 2145-2233)
- `.planning/phases/08-dashboard/08-CONTEXT.md`, `08-UI-SPEC.md`, `.planning/ROADMAP.md` Phase 8, `PLAN.md` Dashboard, `.planning/UI-MAP.md` gap 1, `.planning/phases/07-first-run-setup-guide/07-07-PLAN.md`, `.claude/CLAUDE.md`
- Probes run this session: scratch copy of `api/` with Patterns 1-3 applied (event, undo, fill, reset, backfill, stats, gaps assertions all passed); the existing test modules run against it; `find_answer` timing (1000 links); `lib/dashboard.ts` under `node --test`; SQLite format/boundary probe

### Secondary / Tertiary
- None needed (no external technology in scope).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH. No additions; versions measured
- Architecture: HIGH. Every write point read; changes executed on a copy
- Pitfalls: HIGH for in-repo traps (class collision, hint margin, test breakage, backfill ordering); MEDIUM for `<progress>` rendering on Windows browsers (A3)

**Research date:** 2026-12-06
**Valid until:** 2027-01-06, or until `api/db.py` status writers change

## Project Constraints (from CLAUDE.md)
- Flask + stdlib `sqlite3`, one Python process; data local; no new pip/npm packages; no chart library (PLAN.md, CONTEXT).
- Code runs on Python 3.9 and 3.12: use `typing` (`Tuple[str, ...]`, `List`), no `X | Y` annotations, no `match`.
- Ponytail style: stdlib first, shortest diff, no unrequested abstractions; mark deliberate shortcuts with `# ponytail:` (the gaps rule ceiling; no index on `status_events`).
- `/api/` errors are `{"error": …}` with 4xx/5xx, never 200 with an error key.
- Testable UI logic in `ui/src/lib/*.ts` with colocated `*.test.ts` (`node --test`); 04.2-UI-SPEC tokens only; no inline styles.
- Compliance: the app never submits; this phase adds no submit path (`Save answer` saves a profile answer only).
- GSD workflow enforcement; ask before any git commit (user memory). This research made no commits.

### Verified in-repo values (quoted verbatim; read this session)
- `api/db.py:41-43`: `status TEXT NOT NULL DEFAULT 'new',` / `created_at TEXT NOT NULL DEFAULT (datetime('now')),` / `status_changed_at TEXT NOT NULL DEFAULT (datetime('now'))`
- `api/db.py:59-67`: `-- ponytail: rows for jobs that later leave the queue are never pruned (a few rows per job; list_unanswered filters by` / `-- job status), prune them if the table ever matters` / `CREATE TABLE IF NOT EXISTS unanswered_jobs (` … `PRIMARY KEY (question, job_id)`
- `api/db.py:87-89`: `def init_db() -> None:` / `with closing(connect()) as conn:` / `conn.executescript(SCHEMA)`; `:113` `seed_answers(conn)`
- `api/db.py:213-227`: `def stats(conn) -> dict:` … `"SELECT source, COUNT(*) FROM jobs WHERE %s AND %s >= datetime('now', '-7 days') GROUP BY source"` … `out = {"days": 7, "found": metric("1", "created_at")}` / `for status in ("queued", "dismissed", "applied"):`
- `api/db.py:306-315`: `FILL_STATUSES = ("filling", "ready", "needs_input")` / `QUEUE_STATUSES = ("queued",) + FILL_STATUSES` / `STATUSES = ("new", "dismissed", "queued", "filling", "ready", "needs_input", "applied", "skipped")` / `"dismiss": (("new",), "dismissed"),` / `"queue": (("new",), "queued"),` / `"undo": (("dismissed", "queued"), "new"),` / `"skip": (QUEUE_STATUSES, "skipped"),` / `"applied": (QUEUE_STATUSES, "applied"),`
- `api/db.py:320-329`: `if action == "undo":` … `allowed, to = ("skipped",), "queued"  # 06 D-16: back to Waiting, its tab stays closed` / `with conn:` / `"UPDATE jobs SET status = ?, status_changed_at = datetime('now') WHERE id = ? AND status IN (%s)"`
- `api/db.py:351`: `cur = conn.execute("UPDATE jobs SET status = 'filling', fill_reason = '' WHERE id = ? AND status IN (%s)"`
- `api/db.py:356-365`: `def fill_set(conn, job_id: int, to: str, reason: str = "") -> bool:` / `if to not in ("queued", "ready", "needs_input", "applied"):` / `% (", status_changed_at = datetime('now')" if to == "applied" else "", …)` / `return cur.rowcount == 1`
- `api/db.py:368-372`: `def reset_fill(conn) -> int:` / `"""06 D-03: jobs left mid-fill by a closed app go back to queued (Waiting); status_changed_at is kept."""` / `"UPDATE jobs SET status = 'queued', fill_reason = '' WHERE status IN (%s)"`
- `api/db.py:490-507`: `def list_unanswered(conn) -> List[dict]:` … `"SELECT l.question, l.options, l.seen_at FROM unanswered_jobs l JOIN jobs j ON j.id = l.job_id"` / `" AND j.status IN (%s)" % ",".join("?" * len(QUEUE_STATUSES)), QUEUE_STATUSES):` … `core.find_answer(r["question"], answers, opts) is None` … `return [{"question": q, "times_seen": n, "options": o} for n, _, q, o in out]`
- `api/app.py:36-37`: `app = Flask(__name__, static_folder=None)` / `db.init_db()`
- `api/app.py:116-118`: `@app.get("/api/stats")` / `def stats_get():` / `return jsonify(db.stats(get_db()))`
- `api/app.py:220-230`: `@app.post("/api/jobs/<int:job_id>/<any(dismiss, queue, undo, skip, applied):action>")` … `job = db.set_status(get_db(), job_id, action)`
- `api/app.py:281-283`: `@app.get("/api/questions")` / `def questions_list():` / `return jsonify(db.list_unanswered(get_db()))`
- `api/autofill.py:854`: `n = db.reset_fill(conn)  # 06 D-03: jobs left mid-fill become Waiting and nothing reopens them; here, not in init_db`; `:537` `db.fill_set(conn, slot.job["id"], "applied")`
- `ui/src/App.tsx:113-115`: `{path === '/dashboard' && (` / `<Placeholder name={title} body="This page is not built yet. It will arrive in a later update." />` / `)}`
- `ui/src/components/QuestionsBox.tsx:10`: `export default function QuestionsBox({ questions, onSaved }: { questions: Question[]; onSaved: (question: string) => void }) {`; `:52-53`: `<h2 id="questions" tabIndex={-1}>Questions to answer ({open.length})</h2>` / `<p className="hint">Application forms asked these and Job Helper had no saved answer. Answer once and it fills every open form that asks, and uses your answer next time.</p>`
- `ui/src/lib/queue.ts:53`: `export type Question = { question: string; times_seen: number; options: string[] | null }`; `:56`: ``export const timesAsked = (n: number) => `Asked on ${n} application${n === 1 ? '' : 's'}` ``
- `ui/src/lib/queue.test.ts:73-74`: `assert.equal(timesAsked(1), 'Asked on 1 application')` / `assert.equal(timesAsked(3), 'Asked on 3 applications')`
- `ui/src/usePoll.ts:6`: `export function usePoll<T>(url: string, intervalMs = 30000) {`
- `ui/src/lib/jobText.ts:3-12`: `reed: 'Reed', remotive: 'Remotive', linkedin: 'LinkedIn', indeed: 'Indeed', 'cv-library': 'CV-Library', totaljobs: 'Totaljobs'` / `export const sourceLabel = (source: string) => SOURCES[source] ?? source.charAt(0).toUpperCase() + source.slice(1)`
- `ui/src/components/UndoToast.tsx:4`: `export default function UndoToast({ text, undoing, onUndo, onClose }: { text: string; undoing?: boolean; onUndo?: () => void; onClose: () => void }) {`
- `ui/src/index.css:201`: `section .hint { margin-top: var(--space-sm); }`; `:204`: `.sources { margin: 0 0 var(--space-md); padding: 0; list-style: none; display: grid; gap: var(--space-md); }`; `:207`: `.sources .hint { margin: 0; }`; `:8`: `--fs-label: 14px; --fs-body: 16px; --fs-heading: 20px; --fs-display: 28px;`; `:10`: `--radius-sm: 4px; --radius-md: 8px;`
- `ui/src/components/SourceStatus.tsx:53`: `<ul className="sources">`
- `api/test_api.py:288`: `assert c.get("/api/stats").get_json()["applied"]["total"] == 1`; `:320-321`: `def empty_metric():` / `return {"total": 0, "by_source": {}}`
- `api/test_ui_smoke.py:41`: `FAULTS = {"jobs": False, "settings": False, "queue": False, "questions": False, "setup": False, "open": None, "open_delay": 0, "undo_delay": 0, "save_delay": 0}`; `:79`: `db.list_unanswered = faulty("questions", db.list_unanswered)`; `:205`: `expect(page.get_by_text("This page is not built yet. It will arrive in a later update.", exact=True)).to_be_visible()`; `:1974`: `with page.expect_response(lambda r: r.url.endswith("/api/questions") and r.request.method == "GET"):`; `:1992`: `expect(visa.get_by_text("Asked on 2 applications", exact=True)).to_be_visible()`; `:1996`: `expect(notice.get_by_text("Asked on 1 application", exact=True)).to_be_visible()`
