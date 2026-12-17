---
phase: 08-dashboard
verified: 2026-12-17T00:00:00Z
status: human_needed
score: 8/8 must-haves verified
covered_files:
  - ".planning/phases/08-dashboard/08-01-PLAN.md"
  - ".planning/phases/08-dashboard/08-01-SUMMARY.md"
  - ".planning/phases/08-dashboard/08-02-PLAN.md"
  - ".planning/phases/08-dashboard/08-02-SUMMARY.md"
  - ".planning/phases/08-dashboard/08-03-PLAN.md"
  - ".planning/phases/08-dashboard/08-03-SUMMARY.md"
  - ".planning/phases/08-dashboard/08-04-PLAN.md"
  - ".planning/phases/08-dashboard/08-04-SUMMARY.md"
  - "api/app.py"
  - "api/db.py"
  - "api/test_api.py"
  - "api/test_autofill.py"
  - "api/test_ui_smoke.py"
  - "ui/src/App.tsx"
  - "ui/src/components/QuestionsBox.tsx"
  - "ui/src/components/SourceTable.tsx"
  - "ui/src/components/StatTiles.tsx"
  - "ui/src/index.css"
  - "ui/src/lib/dashboard.test.ts"
  - "ui/src/lib/dashboard.ts"
  - "ui/src/lib/queue.test.ts"
  - "ui/src/lib/queue.ts"
  - "ui/src/pages/Dashboard.tsx"
covered_digest: "v3:sha256:cbdc60b35ace9ded9921552081e259ac8b9b620710479531708325be44febad3"
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "Run `.venv/bin/python api/test_ui_smoke.py --serve`, open http://localhost:8765/dashboard at 1280px and 320px, light and dark (Chrome/Edge)"
    expected: "Five tiles in a row at 1280; 2x2 plus a full-width Average match score tile at 320; grey delta lines with arrows; progress bars with a muted fill on a lighter track; Tab alone reaches the Profile gaps controls with a visible focus ring; saving an answer shows the toast while focus stays on the next question"
    why_human: "Visual appearance and keyboard feel. The Playwright smoke tests assert geometry and no horizontal scroll, but not how it looks. 08-04-SUMMARY lists this check as not done."
  - test: "Confirm the WR-01 rule: a profile gap for a finished (applied/skipped/dismissed) job clears once ANY saved answer matches the question, whatever the options"
    expected: "Answering a gap on the Dashboard removes it for good, and queue jobs still use their exact per-job options match"
    why_human: "A logic change made in the review-fix round that 08-REVIEW-FIX.md itself flags for a human decision on whether 'any saved answer' is right."
  - test: "Confirm the WR-02 edge: an old database with no `status_events_backfilled` marker and an already-empty log is backfilled once more on its first start after the fix"
    expected: "Accepted as a one-time harmless re-run (it rebuilds events from current statuses)"
    why_human: "Product decision recorded as a known residual edge in 08-REVIEW-FIX.md."
---

# Phase 8: Dashboard Verification Report

**Phase Goal:** The person sees how their search is going: weekly stats (found, queued, applied, dismissed this week vs last week, per source, average match score of applied jobs) and profile gaps (most-asked unanswered questions with an inline answer box)
**Verified:** 2026-12-17
**Status:** human_needed
**Re-verification:** No, initial verification

Evaluation scope: commits 9eaaef6, f3427bb, b406f40, 54afe93 and the review fixes in a968f8f (`git log 221c827..HEAD`).

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Weekly stats: found, queued, applied, dismissed, this week vs last week, shown on /dashboard | VERIFIED | `db.stats` (api/db.py:231-254) returns `{days, this_week, last_week}`; `Dashboard.tsx` polls `/api/stats` and renders `StatTiles` (5 tiles, deltaLine vs last week); App.tsx mounts `<Dashboard />` at `/dashboard`, placeholder removed. Direct check with a temp DB: found 2/1, queued 2/0, applied 1/0, dismissed 1/0 across the two windows. |
| 2 | Per-source breakdown | VERIFIED | `stats()` fills `by_source` for every metric; `SourceTable.tsx` + `sourceRows` list sources with progress bars, hide sources at zero in both weeks. Seen in the API output above (`by_source: {reed:1, remotive:1}`). |
| 3 | Average match score of applied jobs, both windows | VERIFIED | `stats()` AVG(j.score) over applied events per window (null when none); `avgText`/`avgDelta` render "—" and the neutral lines; tested in dashboard.test.ts. Live check: `avg_score: 50.0` this week, `null` last week. |
| 4 | Status history is logged correctly (D-01/D-02/D-03): one event per counted change, none for worker tab moves or startup reset, undo deletes the matching event, backfill once | VERIFIED (behavioral) | `_log_status` and the undo DELETE inside the `with conn:` of `set_status`; `fill_set` logs only on `applied`; backfill guarded by the `status_events_backfilled` setting. Named tests pass: `test_api.py` (78 ok), `test_autofill.py` (74 ok). Live check: dismiss then undo gives dismissed 0; a refused action (409) logs nothing. |
| 5 | Profile gaps: every unanswered question across all jobs, most-asked first, with an inline answer box | VERIFIED | `GET /api/questions?all=1` passes `db.STATUSES` (app.py:283-284); `list_unanswered` generalised (db.py:530+); `Dashboard.tsx` polls it and renders the reused `QuestionsBox` with "Profile gaps" heading and hint; saves via the unchanged `POST /api/questions`. Queue page keeps its default heading and open-queue list. |
| 6 | "Asked in {n} applications" wording on both pages (D-15) | VERIFIED | `ui/src/lib/queue.ts` `timesAsked`; queue.test.ts updated; UI suite 127 pass. |
| 7 | Empty state, error states and loading state | VERIFIED | Dashboard.tsx: "No jobs found in the last 2 weeks." with Setup/Settings links when `isEmpty`; separate error states for stats and gaps; `aria-busy` loading. Covered by `test_dashboard_errors` and `test_dashboard_empty` in the Playwright smoke suite (56 ok). |
| 8 | 320px layout (backstop truths: tile wrap, 4-digit number, long source name, 10 sources, long question) | VERIFIED by browser test, see human item 1 for visual look | `test_dashboard_layout_320` and `test_dashboard_gaps` run in real Chromium in light and dark and assert no horizontal scroll, 2x2 tile geometry, 64px minimum bar, aligned header. Passed. |

**Score:** 8/8 truths verified (0 present, behavior-unverified)

### Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| `api/db.py` (status_events, _log_status, stats, list_unanswered, backfill) | VERIFIED | Exists, substantive, wired from set_status, fill_set, init_db, app.py |
| `api/app.py` (`?all=1`) | VERIFIED | One-line wiring present |
| `ui/src/lib/dashboard.ts` + test | VERIFIED | Imported by StatTiles, SourceTable and Dashboard |
| `ui/src/pages/Dashboard.tsx`, `StatTiles.tsx`, `SourceTable.tsx` | VERIFIED | Wired in App.tsx; data flows from `/api/stats` (real SQL) |
| `QuestionsBox.tsx` heading/hint props | VERIFIED | Defaults keep the Queue wording |
| `api/static` build | VERIFIED | `test_setup.py` "ui build: fresh", 15 ok |

### Key Link Verification

| From | To | Status |
|------|----|--------|
| `set_status` to `status_events` | `_log_status` / undo DELETE in the same transaction | WIRED |
| `stats` to `status_events JOIN jobs` | GROUP BY source over 14 days | WIRED |
| `questions_list` to `list_unanswered` | `db.STATUSES` when `?all=1` | WIRED |
| `Dashboard.tsx` to `/api/stats` and `/api/questions?all=1` | two independent `usePoll`s | WIRED |
| `Dashboard.tsx` to `QuestionsBox` | heading, hint, `onSaved` toast and refresh | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|----------|------|--------|-----------|--------|
| StatTiles/SourceTable | `stats` | `/api/stats` to SQL over `jobs` and `status_events` | Yes | FLOWING |
| QuestionsBox (Dashboard) | `gaps.data` | `/api/questions?all=1` to `unanswered_jobs` | Yes | FLOWING |

### Behavioral Spot-Checks and Test Runs

| Check | Result | Status |
|-------|--------|--------|
| `.venv/bin/python api/test_api.py` | ok: 78 tests | PASS |
| `.venv/bin/python api/test_autofill.py` | ok: 74 tests (the printed traceback is an intentional fault-injection test) | PASS |
| `.venv/bin/python api/test_setup.py` | ok: 15 tests, ui build fresh | PASS |
| `.venv/bin/python api/test_ui_smoke.py` | ok: 56 tests (documented as occasionally flaky; passed this run) | PASS |
| `npm test` in ui | 127 pass, 0 fail | PASS |
| `npm run lint` in ui | 2 pre-existing react warnings in App.tsx, no errors | INFO |
| Ad-hoc stats/undo/409 run against a temp DB | numbers as expected | PASS |

### Probe Execution

No probes declared. Skipped.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| UI-03 | 08-01, 08-02, 08-03, 08-04 (all `requirements: [UI-03]`) | Dashboard with weekly stats and profile gaps | SATISFIED | Truths 1-8. ROADMAP Phase 8 maps only UI-03; no orphaned IDs. REQUIREMENTS.md lists UI-03 without a checkbox or traceability row, so there is nothing to tick there. |

### Anti-Patterns Found

None. No TBD/FIXME/XXX in the phase's files; no stubs, no hardcoded empty data reaching the render path. Review findings WR-01 and WR-02 were fixed in a968f8f and the new tests pass.

### Human Verification Required

1. **Visual and keyboard check of the Dashboard**
   - **Test:** `.venv/bin/python api/test_ui_smoke.py --serve`, open `/dashboard` at 1280px and 320px, light and dark.
   - **Expected:** layout, grey delta lines with arrows, progress bar look, visible focus ring, toast with focus kept on the next question.
   - **Why human:** appearance and feel; the executor did not do this check.
2. **WR-01 semantic decision:** is "any saved answer clears a finished job's gap" right?
3. **WR-02 residual edge:** accept one extra backfill for an old database with no marker and an empty log?

### Gaps Summary

No gaps. Every roadmap criterion and plan must-have is implemented, wired and backed by passing tests. The status is `human_needed` only because the plan's own end-of-phase visual check is still pending and the review-fix round left two logic decisions flagged for a human.

---

_Verified: 2026-12-17_
_Verifier: Claude (gsd-verifier)_
