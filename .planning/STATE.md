---
gsd_state_version: "1.0"
current_phase: "4.2"
current_phase_name: UI Shell, Settings and Jobs List
status: executing
stopped_at: Completed 04.2-06-PLAN.md
last_updated: "2026-11-16T20:32:22.669Z"
last_activity: 2026-11-15
last_activity_desc: Phase 4.2 execution started
state_head: e2d3ef83206faa447577311c7be6292bc7fa5514
progress:
  total_phases: 9
  completed_phases: 3
  total_plans: 28
  completed_plans: 26
  percent: 33
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-09-29)

**Core value:** Surface well-ranked jobs and pre-fill applications so the person only reviews and submits. The app never clicks Submit.
**Current focus:** Phase 4.2 — UI Shell, Settings and Jobs List

## Current Position

Phase: 4.2 (UI Shell, Settings and Jobs List) — EXECUTING
Plan: 7 of 7
Status: Ready to execute
Last activity: 2026-11-15 — Phase 4.2 execution started

Progress: [███░░░░░░░] 33%

## Performance Metrics

**Velocity:**
- Total plans completed: 7
- Average duration: - min
- Total execution time: 0.0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 1 | 3 | - | - |
| 02 | 4 | - | - |

**Recent Trend:**
- Last 5 plans: -
- Trend: -

*Updated after each plan completion*
**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 02 P01 | 15 min | 2 tasks | 5 files |
| Phase 02 P02 | 10 min | 2 tasks | 4 files |
| Phase 02 P03 | 6 min | 2 tasks | 2 files |
| Phase 02 P04 | 1 session | 2 tasks | 0 files |
| Phase 04.2 P01 | 20min | 3 tasks | 12 files |
| Phase 04.2 P02 | 15min | 2 tasks | 8 files |
| Phase 04.2 P03 | 15min | 3 tasks | 7 files |
| Phase 04.2 P05 | 15min | 2 tasks | 10 files |
| Phase 04.2 P06 | 20min | 3 tasks | 8 files |

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- [Roadmap]: API-first, bottom-up build order (pure logic, then threads, then Playwright); UI (v2) is not in this roadmap
- [Phase 02]: Watcher tick returns None when FETCH_LOCK is busy so it polls after the manual fetch; watcher starts only from __main__ (WERKZEUG_RUN_MAIN guard)
- [Phase 02]: Adzuna redirect_url stored as bare scheme://host/path for UNIQUE url dedupe; predicted salary stored empty
- [Phase 02]: 02-03: PUT /api/settings wakes the watcher only for reed_api_key, adzuna_app_id, adzuna_app_key, career_fields, computed from request keys
- [Phase 02]: 02-03: GET /api/watcher returns in-memory watcher.status() only, never settings, so keys cannot leak
- [Phase 02]: 02-04: Phase 2 live check ran Reed-only plus keyless Remotive; Adzuna removed by quick 261021-wez. Reed A5 field names confirmed, dedupe holds, bad key isolated, interval applies live

### Pending Todos

None yet.

### Blockers/Concerns

- [Phase 4]: DETAIL-02 needs a Playwright retry, but the Playwright thread is built in Phase 5 (FILL-01). Plan Phase 4 with the retry behind a small hook that Phase 5 wires to the browser thread, so the single-thread rule is not broken.
- [Phase 4]: Gmail alerts (GMAIL-01) need to run on the watcher's 5 min interval from Phase 2; plan the wiring in Phase 4.
- [Phase 4]: Alert parsers need real sample emails from the person; ask for them before planning.

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
|---|-------------|------|--------|-----------|
| 261021-wez | Remove Adzuna job source | 2026-10-21 | 4271a28 | [261021-wez-remove-adzuna-job-source](./quick/261021-wez-remove-adzuna-job-source/) |

### Roadmap Evolution

- Phase 4.1 inserted after Phase 4: Better ranking for LinkedIn/Indeed alert jobs: cross-source description lookup (Reed/employer ATS, strict title+company+location match), paste-a-description box, partial-info fair scoring, title+company dedupe for ID-less alert links
- Phase 4.2 inserted after Phase 4.1: UI slices 1-2 pulled forward (see .planning/UI-MAP.md): shell, Settings, Jobs list view on existing APIs
- Phase 4.3 inserted after Phase 4.2: UI slice 3 pulled forward (see .planning/UI-MAP.md): motion swipe deck

## Deferred Items

Items acknowledged and deferred at milestone close, most recent first:

| Category | Item | Status | Deferred At | Milestone |
|----------|------|--------|-------------|-----------|
| *(none)* | | | | |

## Session Continuity

Last session: 2026-11-16T20:32:22.542Z
Stopped at: Completed 04.2-06-PLAN.md
Resume file: None
