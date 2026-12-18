# Phase 8: Dashboard - Context

**Gathered:** 2026-12-05
**Status:** Ready for planning

<domain>
## Phase Boundary

Replace the `/dashboard` placeholder with a page showing how the search is going.
- Weekly stats: found, queued, applied and dismissed, this week vs last week; a per-source breakdown; average match score of applied jobs.
- Profile gaps: the most-asked unanswered questions, each answered inline. (removed 2026-12-17, see D-16)

The phase adds the backend pieces those need: a status-change log, the two-week stats, and an all-time gaps query (removed 2026-12-17, see D-16).

</domain>

<decisions>
## Implementation Decisions

### How counts are kept
- **D-01:** A new `status_events` table (job_id, status, at) gets one row per status change. It is written at the single status-write points that already set `status_changed_at`: `db.py` transition UPDATE ~line 326, and the fill/applied write ~line 363.
  - The stats count events, so "queued this week" includes jobs since applied or skipped.
  - "Found" keeps counting `jobs.created_at`.
  - The worker's internal fill statuses (filling, ready, needs_input) are not logged as events; only queued, dismissed, applied and skipped matter for stats.
  - The 06 D-03 startup reset back to queued keeps `status_changed_at`, so it must not log a new queued event.
  - **Reversibility:** reversible. It is a new table created with `CREATE TABLE IF NOT EXISTS`; dropping it loses only history.
- **D-02:** An undo deletes the job's latest event for the status being undone. A mis-swipe dismiss followed by an undo does not count as dismissed, and the same applies to queue then undo, and skip then undo.
- **D-03:** Backfill once at startup, only when `status_events` is empty: one event per existing job whose status is queued, dismissed, applied or skipped, at its `status_changed_at`. Day-one numbers then match what today's `db.stats` shows.
  - **User-approved deviation (2026-12-17, plan check):** a job left mid-fill (filling, ready, needs_input) is also backfilled, as one `queued` event. `init_db` runs before `autofill.start()` resets those jobs to queued, so without this they would be queued with no event (research Pitfall 2 / A1). Implemented in 08-01 Task 2.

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

### Reversed after verification (2026-12-17, user-decided)
- **D-16:** Profile gaps are not on the Dashboard. Unanswered questions stay on the Apply queue page only (its "Questions to answer" box, open-queue list). Supersedes D-07, D-08 and D-09, the Profile gaps half of D-12, and the gaps sentence of D-13.
  - **Removed:** the Dashboard gaps poll, box, saved-answer toast and load error; the QuestionsBox heading and hint props; the all-time option on `GET /api/questions`; and `db.list_unanswered`'s statuses parameter with the WR-01 finished-job rule, so it is queue-only again (quick task 261217-uq1).
  - **Kept:** D-15 "Asked in n applications" on the Apply queue; D-01 to D-06, D-10, D-11 and D-14; and the WR-02 once-only backfill marker.

### Added after verification (2026-12-18, user-decided)
- **D-17:** A "Waiting for you" section sits above "This week": new jobs scoring 90 or more, and the Apply queue count with its oldest job's age. Both are as of now, not weekly, each links to its page, and the section is hidden when both are 0. The per-source table (D-11) gains a Score column: the average for jobs found this week (quick task 261218-hxn).

### Claude's Discretion
- API shape. Either extend `GET /api/stats` with `this_week`/`last_week` and `avg_score`, or add an endpoint. Keep it consistent with UI-MAP gap note 1.
- Gaps endpoint naming, e.g. `GET /api/questions?all=1` or a new route.
- Refresh cadence (`usePoll`, as on other pages), exact wording, and how `lib/` splits the arrow/delta wording for `node --test`.
- Whether skipped counts appear in a tile. Only the four PLAN.md metrics are required; skipped may stay off the page.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope and behaviour
- `.planning/ROADMAP.md` §"Phase 8: Dashboard": goal
- `PLAN.md` §"Dashboard" (lines ~87-92): weekly stats, CSS bars, profile gaps wording ("Asked in 4 applications: …")
- `.planning/UI-MAP.md`: gap 1 (this week vs last week, average score), slice plan (Dashboard slices 4 and 6)

### UI contracts
- `.planning/phases/04.2-ui-shell-settings-and-jobs-list/04.2-UI-SPEC.md`: tokens, spacing and typography
- `.planning/phases/04.2-ui-shell-settings-and-jobs-list/04.2-CONTEXT.md`: router, no new packages (D-03), `lib/` + `node --test` (D-04/D-05), smoke test (D-06)
- `.planning/phases/06-apply-queue-api/06-UI-SPEC.md` and `06-CONTEXT.md` D-11 to D-14: QuestionsBox behaviour; applied history belongs on the Dashboard
- `.planning/phases/07-first-run-setup-guide/07-CONTEXT.md` D-08/D-11: the `/setup` route the empty state links to

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `ui/src/components/QuestionsBox.tsx`: answer UI with choices, paging by 5, save via `POST /api/questions`; needs heading and hint props
- `ui/src/lib/queue.ts` (`choiceMode`, `displayQuestion`, `timesAsked`): question wording helpers
- `ui/src/usePoll.ts`, `ui/src/api.ts` `request`, `ui/src/lib/errors.ts` `messageFor`
- `api/db.py` `stats()` (line ~213): the current 7-day metric helper, to extend
- `api/db.py` `list_unanswered()` (line ~490): the gaps query to generalise; the status filter is the only part to drop

### Established Patterns
- Status writes go through one guarded UPDATE in `db.py` (transitions ~326, worker writes ~363), so the event INSERT goes in the same transactions.
- Schema changes use `CREATE TABLE IF NOT EXISTS` / the guarded `ALTER TABLE` pattern; there are no migrations.
- Python tests run against a real Flask app on a temp DB (`JOBHELPER_DB`), e.g. `.venv/bin/python api/test_api.py`.

### Integration Points
- `ui/src/App.tsx`: replace the `/dashboard` Placeholder with `<Dashboard />`
- `GET /api/stats` is not consumed by the UI yet, so its shape can change freely
- `POST /api/jobs/<id>/undo` path: must delete the matching event (D-02)

</code_context>

<specifics>
## Specific Ideas

- Tile delta line: "↑ 3 from 12 last week" / "↓ 2 from 5 last week" / "Same as last week".
- Gaps row: "Asked in 4 applications: *Do you have a full UK driving licence?*"

</specifics>

<deferred>
## Deferred Ideas

None. The discussion stayed within phase scope.

</deferred>

---

*Phase: 08-dashboard*
*Context gathered: 2026-12-05*
