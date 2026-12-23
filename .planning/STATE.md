---
gsd_state_version: "1.0"
current_phase: "4.1"
current_phase_name: Better LinkedIn and Indeed Ranking
status: verifying
stopped_at: Phase 8 complete, ready to verify Phase 4.1
last_updated: "2026-12-23T19:22:14.683Z"
last_activity: 2026-12-23
last_activity_desc: Phase 8 complete, transitioned to Phase 4.1
state_head: 1b9d30a4a5b1f2a421304756a9cb36faeccaa8d1
progress:
  total_phases: 11
  completed_phases: 4
  total_plans: 54
  completed_plans: 53
  percent: 50
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-09-29)

**Core value:** Surface well-ranked jobs and pre-fill applications so the person only reviews and submits. The app never clicks Submit.
**Current focus:** Human checks before handing the app over (see .planning/HANDOVER.md)

## Current Position

Phase: 4.1 — Better LinkedIn and Indeed Ranking
Plan: 4
Status: All phases built; human checks and two verification reports (4.1, 4.2) plus Phase 7's are left
Last activity: 2026-12-23 - Fixed the LinkedIn alert reader crash on apply-now emails

Progress: [█████░░░░░] 50%

## Performance Metrics

**Velocity:**
- Total plans completed: 11
- Average duration: - min
- Total execution time: 0.0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 1 | 3 | - | - |
| 02 | 4 | - | - |
| 8 | 4 | - | - |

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
| Phase 04.3 P01 | 14min | 3 tasks | 9 files |
| Phase 04.3 P02 | 6min | 2 tasks | 2 files |
| Phase 04.3 P03 | 15min | 3 tasks | 5 files |
| Phase 04.3 P04 | n/a | 3 tasks | 6 files |
| Phase 05 P01 | 40min | 3 tasks | 6 files |
| Phase 05 P02 | 25min | 3 tasks | 7 files |
| Phase 05 P03 | 35min | 2 tasks | 3 files |
| Phase 05 P04 | 45 min | 3 tasks | 3 files |
| Phase 05 P05 | 25 min | 2 tasks | 5 files |
| Phase 07 P01 | 25 min | 3 tasks | 9 files |
| Phase 07 P02 | 20 min | 2 tasks | 7 files |
| Phase 07 P03 | 15 min | 2 tasks | 8 files |
| Phase 07 P04 | 25 min | 2 tasks | 5 files |
| Phase 07 P05 | 20 min | 3 tasks | 11 files |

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
- [Phase 04.3]: 04.3-01: Swipe is the default view; only exact swipe/list accepted from localStorage jobhelper.view
- [Phase 04.3]: 04.3-01: deck buttons sit outside the card; a pasted re-score pins the card on top until the next action
- [Phase 04.3]: motion pinned exactly at 14.14.0 (human-approved legitimacy gate), installed with --ignore-scripts; lockfile adds only motion, framer-motion, motion-dom, motion-utils, tslib
- [Phase 04.3]: 04.3-03: deck passes only cards not mid-action to act(), so last-card h1 focus works under rapid key presses
- [Phase 04.3]: 04.3-04: swipe thresholds (120px or 40% of card width, 500 px/s flick after 40px), 12 degree tilt, stamps, labels, hint and Swipe default approved at the human check
- [Phase 05]: 05-01: launch_visible shares one _launch channel loop with launch_headless; not-installed memo unchanged
- [Phase 05]: 05-01: requeue cooldown (10 min) is in memory only; a failed tab open goes on the cooldown before the write back
- [Phase 05]: Required unchecked checkbox is red (not filled); optional one answered No is skipped
- [Phase 05]: unanswered records only required text/textarea/select/radio/checkbox questions, once per job; widgets and file inputs never
- [Phase 05]: Cover letter built lazily, only when an empty cover-letter text area is scanned (db.cover_letter_text)
- [Phase 05]: 05-03: one Apply click per job decided in Python; password check runs before the has-form branch
- [Phase 05]: 05-04: a final submit is judged in Python from the control's text (_is_final for form submits, whole-text CLICK_FINAL_RE for non-form clicks); a bare Apply outside a form never counts
- [Phase 05]: 05-04: _flush raises SQLite errors so _drain logs them and the next tick retries the submit write; deliberate departure from raise-and-crash for the autofill thread
- [Phase 05]: 05-05: job-board tabs hold a cap slot with needs_input and are never scanned, clicked or filled; the panel op answers only a board slot's top frame
- [Phase 07]: Sign-in flag google_signin_done is written lazily by the next /api/setup read after the window closes (D-31)
- [Phase 07]: Cover letter returned on profile responses (cover_letter, cover_letter_default), not settings
- [Phase 07]: Health wait and browser open live in Python main(), not batch, so they are tested on this Mac; an already-running instance only gets a tab (D-06)
- [Phase 07]: 07-03: Setup redirect only at / on first answer of the page load; poll error renders Jobs without redirect
- [Phase 07]: 07-03: Setup poll 5 s on /setup, 30 s elsewhere, refreshed on path change and on Profile/Settings save
- [Phase 07]: 07-04: Go to controls are links styled as buttons with data-from=/setup; first open row decided once in state, never a controlled prop
- [Phase 07]: 07-05: useHashTarget scrolls a field's section h2 into view and focuses with preventScroll so the title stays visible; came-from marker only via data-from links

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
| 261121-psv | Autofill window via normal launch + CDP attach | 2026-11-21 | 9fe691c | [261121-psv-autofill-window-via-cdp-connect-so-googl](./quick/261121-psv-autofill-window-via-cdp-connect-so-googl/) |
| 261121-qy7 | Sign in to Google button (portless one-off sign-in) | 2026-11-21 | 9fe691c | [261121-qy7-sign-in-to-google-button-one-off-plain-c](./quick/261121-qy7-sign-in-to-google-button-one-off-plain-c/) |
| 4 | Jobs page: filter by job site | 2026-11-21 | 6208a83 | — |
| 261121-slu | Board tab popup to employer site becomes the autofill tab | 2026-11-21 | a9e48a2 | [261121-slu-board-tab-popup-to-employer-site-becomes](./quick/261121-slu-board-tab-popup-to-employer-site-becomes/) |
| 261121-tsq | Profile page: CV upload and editable details | 2026-11-21 | aeb931d | [261121-tsq-profile-page-cv-upload-and-editable-deta](./quick/261121-tsq-profile-page-cv-upload-and-editable-deta/) |
| 261217-uq1 | Remove Profile gaps from the Dashboard | 2026-12-18 | 8771764 | [261217-uq1-remove-profile-gaps-from-the-dashboard](./quick/261217-uq1-remove-profile-gaps-from-the-dashboard/) |
| 261218-hxn | Dashboard next-step tiles and score by website | 2026-12-18 | 383dad0 | [261218-hxn-dashboard-next-step-tiles-and-score-by-w](./quick/261218-hxn-dashboard-next-step-tiles-and-score-by-w/) |
| 261218-mlh | Address fields, Yes/No saved answers, Skills under the CV | 2026-12-18 | 327999c | [261218-mlh-address-fields-yes-no-saved-answers-skil](./quick/261218-mlh-address-fields-yes-no-saved-answers-skil/) |
| 261218-ph3 | Button to finish Google sign-in (macOS stayed stuck) | 2026-12-18 | 80f96e7 | [261218-ph3-finish-google-sign-in-button](./quick/261218-ph3-finish-google-sign-in-button/) |
| 261219-k4r | Browser message, skip confirm, hidden CV upload, Apply queue layout, icon | 2026-12-19 | cd888d6 | [261219-k4r-browser-message-skip-confirm-hidden-cv-queue](./quick/261219-k4r-browser-message-skip-confirm-hidden-cv-queue/) |
| 261219-w7c | Job Helper opens in the same window as the applications | 2026-12-19 | 3e8ba9f | [261219-w7c-app-opens-in-its-own-window](./quick/261219-w7c-app-opens-in-its-own-window/) |
| 261219-x2e | Remove expired jobs | 2026-12-19 | 1576b98 | [261219-x2e-remove-expired-jobs](./quick/261219-x2e-remove-expired-jobs/) |
| 261221-dst | Score jobs by distance | 2026-12-21 | edfc273 | [261221-dst-distance-scoring](./quick/261221-dst-distance-scoring/) |
| 261221-cvm | CV match counts for more | 2026-12-21 | 474b848 | [261221-cvm-cv-match-scoring](./quick/261221-cvm-cv-match-scoring/) |
| 261221-sw2 | Autofill bar: pick answers to save, search the answers, page monitoring switch | 2026-12-21 | 5b618b1 | [261221-sw2-autofill-bar-pick-answers-to-save-search](./quick/261221-sw2-autofill-bar-pick-answers-to-save-search/) |
| 261221-u39 | Movable autofill bar that follows a board's application tab, Show answers everywhere, Remove | 2026-12-21 | 689d3f6 | [261221-u39-autofill-bar-can-be-dragged-it-follows-a](./quick/261221-u39-autofill-bar-can-be-dragged-it-follows-a/) |
| 261221-uzf | Indeed match emails in the new layout | 2026-12-21 | 8f33d15 | [261221-uzf-indeed-match-emails-in-the-new-layout](./quick/261221-uzf-indeed-match-emails-in-the-new-layout/) |
| 261221-v80 | Open CV-Library pages in the person's own browser, because CV-Library blocks Job Helper's window | 2026-12-21 | 4281849 | [261221-v80-open-cv-library-pages-in-the-person-s-ow](./quick/261221-v80-open-cv-library-pages-in-the-person-s-ow/) |
| 261221-wc2 | Fill script-built dropdowns (Greenhouse react-select, hibob bob select) from saved answers | 2026-12-21 | 0e8ea5f | [261221-wc2-fill-script-built-dropdowns-comboboxes-f](./quick/261221-wc2-fill-script-built-dropdowns-comboboxes-f/) |
| 261222-020 | Closing a job tab skips the job; the bar's Skip job becomes Add to queue; job cards say Apply | 2026-12-22 | 4452f8e | [261222-020-closing-a-job-tab-skips-the-job-bar-add-](./quick/261222-020-closing-a-job-tab-skips-the-job-bar-add-/) |
| 261223-n9g | UI tidy-up from UI-REVIEW #2, #3, #5, #6, #9, #10: chip group names, Profile save, quieter queue rows, Setup steps, swipe hint | 2026-12-23 | 2b691e3 | [261223-n9g-ui-fixes-from-the-ui-review-chip-group-l](./quick/261223-n9g-ui-fixes-from-the-ui-review-chip-group-l/) |
| 261223-o38 | Read CV skills from PDF uploads (bullet glyphs, wrapped lines, letter-spaced and one-word headings) | 2026-12-23 | a6bfb53 | [261223-o38-make-cv-skill-extraction-work-on-pdf-upl](./quick/261223-o38-make-cv-skill-extraction-work-on-pdf-upl/) |
| 261223-oq1 | Setup and Settings help links open in the person's own browser, so Google allows sign-in | 2026-12-23 | 7655f46 | [261223-oq1-setup-help-links-open-in-the-person-s-ow](./quick/261223-oq1-setup-help-links-open-in-the-person-s-ow/) |
| 261223-q72 | The autofill bar stays on application pages (stale window-closed signal made a second connection) | 2026-12-23 | 9245bea | [261223-q72-bar-disappears-stale-window-closed-signa](./quick/261223-q72-bar-disappears-stale-window-closed-signa/) |
| 26 | LinkedIn apply-now alert emails no longer crash the alert reader (nested card links) | 2026-12-23 | 1b9d30a | — |

### Roadmap Evolution

- Phase 4.1 inserted after Phase 4: Better ranking for LinkedIn/Indeed alert jobs: cross-source description lookup (Reed/employer ATS, strict title+company+location match), paste-a-description box, partial-info fair scoring, title+company dedupe for ID-less alert links
- Phase 4.2 inserted after Phase 4.1: UI slices 1-2 pulled forward (see .planning/UI-MAP.md): shell, Settings, Jobs list view on existing APIs
- Phase 4.3 inserted after Phase 4.2: UI slice 3 pulled forward (see .planning/UI-MAP.md): motion swipe deck
- Phase 7 added: First-run Setup Guide (Start.bat Python check and install; in-app Setup checklist with links and help for every prerequisite)
- Phase 8 added: Dashboard: weekly stats (this week vs last week, per source, average score of applied jobs) and profile gaps
- Phase 9 added: Adzuna Job Source (removed 2026-10-21 by quick 261021-wez as not used yet; brought back at the owner's request with in-Setup connect and company picking)

## Deferred Items

Items acknowledged and deferred at milestone close, most recent first:

| Category | Item | Status | Deferred At | Milestone |
|----------|------|--------|-------------|-----------|
| *(none)* | | | | |

## Session Continuity

Last session: 2026-12-18
Stopped at: All phases built and pushed; human checks left
Resume file: .planning/HANDOVER.md
