# Roadmap: Job Helper

## Overview

Job Helper is built API-first and bottom-up: pure logic and data before threads, and threads before Playwright. Phase 1 gets real, ranked jobs visible through the Flask API from one keyless source. Phase 2 adds the watcher thread and the keyed sources so the feed refreshes itself. Phase 3 adds the profile, CV extraction and saved answers that the autofill will draw on. Phase 4 adds Gmail job-alert sources and full job descriptions. Phase 5 adds the single-thread Playwright autofill worker, which fills forms and never clicks Submit. Phase 6 exposes the Apply queue API, including the unanswered-questions flow. The UI pages were first planned for after this roadmap; they were pulled forward into Phases 4.2, 4.3, 6, 7 and 8.

**Where it stands (2026-12-18):** every phase is built and on `master`. What is left is mostly human checks, listed in `.planning/HANDOVER.md`.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Data, Scoring and First Source** - SQLite schema, jobs/settings/stats API, rule-based scoring and Remotive, so real ranked jobs show up through the API (completed 2026-10-16)
- [x] **Phase 2: Watcher and More Sources** - Background watcher thread polling Remotive and Reed on configurable intervals (completed 2026-10-21)
- [x] **Phase 3: Profile and Answers** - CV upload extraction, saved answers with matching, and cover letter template (completed 2026-10-23)
- [x] **Phase 4: Gmail Alerts and Job Details** - LinkedIn, Indeed, CV-Library and Totaljobs alerts via Gmail, plus full job descriptions
- [ ] **Phase 4.1: Better LinkedIn and Indeed Ranking** (INSERTED) - Cross-source descriptions, paste box, partial-info scoring and title+company dedupe for alert jobs
- [ ] **Phase 4.2: UI Shell, Settings and Jobs List** (INSERTED) - App shell, Settings page and Jobs list view on the existing API
- [ ] **Phase 4.3: Swipe View** (INSERTED) - Motion drag-to-swipe deck with keyboard support and view toggle
- [ ] **Phase 5: Autofill Worker** - Single Playwright thread that fills application forms and detects (never performs) Submit
- [ ] **Phase 6: Apply Queue API** - Queue listing, unanswered-questions flow and skip
- [ ] **Phase 7: First-run Setup Guide** - Start.bat checks for Python and installs everything; in-app Setup checklist with links and help for every prerequisite
- [x] **Phase 8: Dashboard** - Weekly stats (this week vs last week, per source, avg score of applied) (completed 2026-12-18)
- [ ] **Phase 9: Adzuna Job Source** - Connect Adzuna inside Setup, search it within the free allowance, and pick companies to watch

## Phase Details

### Phase 1: Data, Scoring and First Source

**Goal**: Real, ranked jobs from Remotive are stored locally and visible through the API, with settings, stats and clear errors
**Depends on**: Nothing (first phase)
**Requirements**: DATA-01, DATA-02, DATA-03, DATA-04, DATA-05, DATA-06, SCORE-01, SCORE-02, SCORE-03, SCORE-04, SRC-01, SRC-02
**Success Criteria** (what must be TRUE):
  1. Starting the app on a fresh machine creates the SQLite database with the `jobs`, `answers`, `unanswered` and `settings` tables, with no manual setup step
  2. After a Remotive fetch (no API key), `GET /api/jobs` returns real listings sorted by score highest first, each with pros/cons and a summary (salary, type, remote status, years of experience, up to 3 "what you'd do" and 3 "what they want" bullets)
  3. Fetching the same Remotive jobs twice does not create duplicate rows (deduplicated by URL), and every new job is scored on insert
  4. `POST /api/jobs/<id>/dismiss`, `/queue` and `/undo` change a job's status and record `status_changed_at`, and `GET /api/stats` returns weekly found/queued/applied/dismissed counts with a per-source breakdown
  5. `GET` then `PUT /api/settings` round-trips career fields, excluded words, minimum salary, location, API keys and poll intervals, and any API error returns an `{"error": ...}` body with a 4xx/5xx status, never 200
  6. `python test_core.py` passes, covering the salary regex, score ordering, pros/cons and excluded words

**Plans:** 3/3 plans complete

Plans:
- [x] 01-01-PLAN.md — Tracer: settings to Remotive fetch to scored, deduplicated jobs in SQLite to ranked GET /api/jobs, plus settings/fetch errors and offline tests (wave 1)
- [x] 01-02-PLAN.md — Full summarize (salary, type, remote, years, bullets) and score rules with pros/cons; api/test_core.py (wave 2)
- [x] 01-03-PLAN.md — Dismiss/queue/undo, ?status filter, weekly stats, re-score on settings save, JSON errors everywhere, local-only guard (wave 2)

### Phase 2: Watcher and More Sources

**Goal**: The job feed refreshes itself in the background from Remotive and Reed
**Depends on**: Phase 1
**Requirements**: SRC-03, WATCH-01, WATCH-02
**Success Criteria** (what must be TRUE):
  1. After saving a Reed key in settings, Reed jobs appear in `GET /api/jobs`, scored and deduplicated
  2. With the app running and nothing triggering a fetch, new jobs appear in the API on the configured poll interval
  3. When one source fails (bad key, network down), the watcher logs it, the other sources still deliver jobs, and the next poll runs as normal
  4. Poll intervals default to Gmail 5 min and APIs 60 min, and changing them in settings changes the polling cadence

**Plans:** 4/4 plans complete

Plans:
**Wave 1**
- [x] 02-01-PLAN.md — Tracer: saved Reed key to watcher thread startup poll to scored Reed jobs in GET /api/jobs; shared run_fetch + lock for POST /api/fetch; watcher behaviour tests (wave 1)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 02-02-PLAN.md — Adzuna (gb) adapter wired into the watcher, plus COVERAGE.md; Adzuna was later removed by quick task 261021-wez and the code stays in git history (wave 2)
- [x] 02-03-PLAN.md — Settings save wakes the watcher, GET /api/watcher status, manual fetch contract tests (409 / 200 with errors / 502) (wave 2)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 02-04-PLAN.md — Real-process check plus human verification with a real Reed key (wave 3, checkpoint)

### Phase 3: Profile and Answers

**Goal**: The person's profile and saved answers exist and can be matched to application form questions
**Depends on**: Phase 1
**Requirements**: PROF-01, PROF-02, PROF-03, PROF-04, PROF-05
**Success Criteria** (what must be TRUE):
  1. Uploading a PDF or DOCX CV pre-fills name, email, phone, LinkedIn and skills in the profile returned by the API
  2. `/api/answers` lists, creates, edits and deletes saved answers
  3. `find_answer` returns the saved answer for a label by exact match, then fuzzy match (similarity 0.85 or higher), and maps it onto the matching dropdown or radio option
  4. An answer that mentions the company name or is longer than 300 characters is not saved
  5. `cover_letter` returns an editable template filled from the profile and the job

**Plans:** 4/4 plans complete

Plans:
**Wave 1**
- [x] 03-01-PLAN.md — Package-legitimacy checkpoint (blocking-human), then pin and install pypdf and python-docx (wave 1, checkpoint)
- [x] 03-02-PLAN.md — Tracer: POST /api/answers to find_answer mapping a differently worded visa label onto a Yes/No option; matching and blocking rules; answers CRUD, seeding and unanswered clearing (wave 1)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 03-03-PLAN.md — Profile and CV upload: api/cv.py, extract_profile (name, email, phone, LinkedIn, skills), GET/PUT /api/profile, POST /api/profile/cv validation, api/data/ gitignored (wave 2)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 03-04-PLAN.md — Cover letter (template file, setting, GET /api/jobs/<id>/cover-letter) plus the capped skills scoring rule and profile-change re-score (wave 3)

### Phase 4: Gmail Alerts and Job Details

**Goal**: Jobs from boards with no public API arrive via Gmail alerts, and any job can show its full description
**Depends on**: Phase 2 (watcher), Phase 3 (skills for scoring alert jobs)
**Requirements**: GMAIL-01, GMAIL-02, DETAIL-01, DETAIL-02
**Success Criteria** (what must be TRUE):
  1. With Gmail credentials stored in `keyring`, job-alert emails are read over IMAP and their jobs appear in `GET /api/jobs`, scored and deduplicated
  2. LinkedIn, Indeed, CV-Library and Totaljobs alerts each have their own parser, and each parser's test passes against a saved sample email
  3. `fetch_details` returns the full description from the page's JSON-LD `JobPosting` block, or the largest text block when there is none
  4. When a page is blocked, it is retried once in Playwright and then marked "open listing to read", and no CAPTCHA is ever attempted

**Plans:** 6/6 plans executed

Plans:
**Wave 1**
- [x] 04-01-PLAN.md — Package-legitimacy checkpoint (human-action, blocking-human), then pin and install beautifulsoup4, keyring and playwright <1.61 (wave 1, checkpoint)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 04-02-PLAN.md — Tracer: PUT /api/gmail (App Password in keyring) to the Gmail tick to read-only IMAP to an alert job in GET /api/jobs; /api/gmail contract; IMAP, SINCE, zero-job warning and Gmail cadence rules; Gmail-only manual fetch (wave 2)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 04-03-PLAN.md — D-17 one-way go/hold checkpoint, then tracer: details_status migration to the details worker to JSON-LD fetch to a re-scored job in GET /api/jobs; extraction, blocked, skip and save rules (wave 3, checkpoint)
- [x] 04-04-PLAN.md — Human exports one real alert per site, executor decodes and scrubs into api/samples/, human finishes the redaction (wave 3, checkpoints)

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 04-05-PLAN.md — Tracer: LinkedIn sample through fake IMAP to GET /api/jobs; Indeed, CV-Library and Totaljobs parsers test-first against their samples; live Gmail human check (wave 4, human gate)
- [x] 04-06-PLAN.md — Tracer: single Playwright browser thread (queue.Queue) retries a page urllib cannot read, with real Chrome; browser rules locked with fakes (wave 4)

### Phase 04.1: Better LinkedIn and Indeed Ranking (INSERTED)

**Goal:** LinkedIn and Indeed alert jobs are ranked on more than a title: their full description is found on a source the app may read, or pasted by the person, and jobs with partial information are scored fairly and deduplicated

Scope (agreed during Phase 4): cross-source description lookup (Reed API or the employer's careers/ATS page, strict title+company+location match, LinkedIn/Indeed never contacted, D-18); a paste-a-description box that re-scores the job; partial-info scoring with a visible label; title+company dedupe for alert links with no job ID
**Requirements**: TBD
**Depends on:** Phase 4
**Plans:** 4/4 plans executed

Plans:
**Wave 1**
- [x] 04.1-01-PLAN.md — Tracer: LinkedIn alert job through the details worker to a Reed search and job-details lookup to a Reed-filled job in GET /api/jobs; strict company+title match, D-05 copy rules, no-key/no-match/failure paths, start-up re-pend of old skipped rows; live Reed human check (D-01..D-05)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 04.1-02-PLAN.md — Tracer: snippet-only job shows summary.partial_info and the partial con in GET /api/jobs, cleared by a Reed fill; neutral skills credit for partial jobs (D-09..D-12)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 04.1-03-PLAN.md — Tracer: PUT /api/jobs/<id>/description re-scores the job with the UI-SPEC validation and errors; a paste always wins over the details worker and re-scores any status (D-06..D-08)

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 04.1-04-PLAN.md — Tracer: the same ID-less Indeed job-match email twice is one row; title+company dedupe for Indeed match, Totaljobs invite and sponsored Indeed links, plus a start-up backfill that keys the oldest stored copy (Claude's Discretion; backfill user-decided)

### Phase 04.2: UI Shell, Settings and Jobs List (INSERTED)

**Goal**: The person can set up the app and work through ranked jobs in the browser: app shell and design tokens, Settings (career fields, filters, keys, Gmail connect, watcher status, Check now) and the Jobs list view
**Requirements**: UI-01 (list view, filter chips, Undo toast), UI-04 (Settings page)
**Depends on:** Phase 4.1 (partial-info flag and paste endpoint)
**Canonical refs:** `.planning/UI-MAP.md` (slices 1-2), `.planning/phases/04.1-better-linkedin-and-indeed-ranking/04.1-UI-SPEC.md` (PartialInfoBadge, PasteDescription), `PLAN.md` (Jobs page)
**Plans:** 7/7 plans executed

Plans:
**Wave 1**
- [x] 04.2-01-PLAN.md — Tracer: deep link, nav, back and 404 through the built UI on the real Flask app; npm test (node --test, strip-types) and request()/error contract; app-level jobs poll drives the nav badge and tab-title unread count; Playwright smoke harness (D-01, D-04..D-07)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 04.2-02-PLAN.md — Tracer: Location save round-trips through PUT /api/settings; every settings field with TagInput, whole-number validation and the masked Reed key echo (UI-04)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 04.2-03-PLAN.md — Tracer: Check now runs POST /api/fetch and refreshes the jobs poll; per-source status rows with relative time; Gmail connect and inline disconnect confirm (UI-04)

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 04.2-04-PLAN.md — Tracer: seeded jobs render as ranked cards with details; Partial info badge, Show 50 more jobs, loading/error/stale/empty states (UI-01)

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 04.2-05-PLAN.md — Tracer: career-field chips and search narrow the list; PasteDescription re-scores a job in place (UI-01, 04.1 forward contract)

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 04.2-06-PLAN.md — Tracer: dismiss then Undo round-trips through the API; focus targets, toast pause, new-jobs pill; keyboard-only and 320px smoke (UI-01, D-02, D-06)

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 04.2-07-PLAN.md — Seeded demo serve mode and full gate, then the blocking human check on seeded data and the real DB (D-10, D-11; human gate)

### Phase 04.3: Swipe View (INSERTED)

**Goal**: Jobs can be triaged one card at a time by dragging, buttons or arrow keys, with a remembered swipe/list toggle
**Requirements**: UI-01 (swipe view)
**Depends on:** Phase 4.2
**Canonical refs:** `.planning/UI-MAP.md` (slice 3), `PLAN.md` (Jobs page, swipe actions), `.planning/phases/04.3-swipe-view/04.3-UI-SPEC.md` (UI decisions, lite)
**Plans:** 4/4 plans executed

Plans:
**Wave 1**
- [x] 04.3-01-PLAN.md — Tracer: Jobs opens in Swipe view with one score-ordered card whose deck buttons dismiss/queue through act() with the 04.2 toast and Undo; pickTop with the paste pin; Swipe/List toggle remembered in localStorage `jobhelper.view` (default Swipe); smoke harness `new_page(view="list")` default and test-name filter (UI-01)
- [x] 04.3-02-PLAN.md — Blocking package-legitimacy checkpoint for motion and its four dependencies, then `motion@14.14.0` exact pin with lockfile (D-03; human gate, runs alongside 04.3-01)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 04.3-03-PLAN.md — Tracer: ArrowLeft/ArrowRight act on the top card with typing, modifier and repeat guards; deck focus rule, end of deck, failed action; layout at 320/1280 light and dark (UI-01)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 04.3-04-PLAN.md — Tracer: motion drag with decideSwipe thresholds, fly-off and spring back shared by buttons and keys; tilt, stamps, reduced motion, overflow clip, hint; full gate, then the blocking human check on the seeded demo (UI-01, D-10; human gate)

### Phase 5: Autofill Worker

**Goal**: Queued jobs get their application forms filled from the profile and saved answers, ready for the person to review and submit
**Depends on**: Phase 3 (profile, answers, cover letter), Phase 4 (job details, Playwright retry)
**Requirements**: FILL-01, FILL-02, FILL-03, FILL-04, FILL-05, FILL-06
**Success Criteria** (what must be TRUE):
  1. All browser work runs on one dedicated Playwright thread fed by a `queue.Queue`, with no cross-thread Playwright calls
  2. A local fixture form is filled from the profile, saved answers and (if the form has the field) a cover letter
  3. Each job ends as `ready` or `needs_input`, and unknown fields are outlined on the page
  4. Up to 5 applications fill at once, each in its own tab, and the cap is a setting
  5. When the person clicks Submit, the app detects it, the job becomes `applied` and the typed answers are captured; the app never clicks Submit itself
  6. On linkedin.com and indeed.com the app opens the page and shows copy-paste answers instead of filling

**Plans:** 5/5 plans executed

Plans:
**Wave 1**
- [x] 05-01-PLAN.md — Tracer: queued job to the autofill thread to tick tasks on the one browser thread to a visible persistent window to a profile-filled form shown as ready; autofill_tabs cap (1-10, live), race-free claim, D-27 restart reset, tab/window close requeue with cooldown, browser-missing pause, single-thread proofs (FILL-01, FILL-04)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 05-02-PLAN.md — Tracer: PLAN.md Form A ends "Needs your input: visa sponsorship"; Form B ends ready with an amber fuzzy visa answer and the cover letter; full plan_field order, radios/checkboxes/widgets/iframes, CV missing, required-only unanswered; shared db.cover_letter_text (FILL-02, FILL-03)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 05-03-PLAN.md — Tracer: listing link, one Apply click, form filled in the same tab; popup adoption, multi-page, login wall, no-form timeout and the never-click-Submit guards with zero POSTs (FILL-02, FILL-05)

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 05-04-PLAN.md — Tracer: the person's Submit marks the job applied, learns the typed answer and frees the slot; trusted-only detection, D-22/D-23 capture rules, idempotency and races; the closed-shadow in-tab bar with Save my answers and Mark as applied (FILL-05)

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 05-05-PLAN.md — Tracer: a job-board job opens untouched with the copy-paste panel; core.is_board for the five D-18 boards, panel gate, --demo harness, full gate and the end-of-phase human check (FILL-06)

### Phase 6: Apply Queue API

**Goal**: The person can manage the Apply queue and resolve unanswered questions through the API
**Depends on**: Phase 5
**Requirements**: QUEUE-01, QUEUE-02, QUEUE-03, QUEUE-04
**Success Criteria** (what must be TRUE):
  1. `GET /api/queue` lists queued jobs with their status, and the same queue is there after restarting the app
  2. The API lists unique unanswered questions across the queue, most frequently seen first
  3. Answering a question saves it and fills it into every open form that asks it
  4. Skipping a job drops it from the queue

**Plans:** 6/6 plans executed

Plans:
**Wave 1**
- [x] 06-01-PLAN.md — Tracer: GET /api/queue + Continue (POST /api/jobs/<id>/open); tabs open only on a queue request (kept through sign-in) or Continue (D-01..D-06, cooldown removed) (wave 1)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 06-02-PLAN.md — Row actions API: Skip closes the tab, undo-of-skip, Mark as applied, Continue fronting/past cap/errors (QUEUE-04, D-05, D-07, D-15, D-16) (wave 2)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 06-03-PLAN.md — Unanswered questions with per-job options in a link table, GET/POST /api/questions, replan fills open forms (wave 3)
- [x] 06-04-PLAN.md — Apply queue page: Open now / Waiting rows, Continue, Skip with Undo, Mark as applied confirm, states, 320px (wave 3)

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 06-05-PLAN.md — Questions to answer box: radio/select/text, drafts, save toast, 320px; end-of-phase gate and human check (wave 4)

**Wave 5** *(gap closure, G-06-4)*
- [x] 06-06-PLAN.md — A person-opened popup from a no-form job tab is adopted and filled; a fresh employer tab from the board gets its own Apply click (SuccessFactors UAT test 4) (wave 5)

**Cross-cutting constraints:**
- Nothing in this plan clicks Submit: every live test asserts COUNTS['POST /post'] == 0

### Phase 7: First-run Setup Guide

**Goal**: A new user on a Windows PC or Mac can get from a fresh clone of the repo to a working app, with every prerequisite set up, guided by the app itself
**Depends on**: Phase 6
**Requirements**: TBD
**Success Criteria** (what must be TRUE):
  1. In a fresh clone, double-clicking `Start.bat` (Windows) or `Start.command` (macOS) on a machine without Python opens the python.org download page and says what to do; with Python 3.9 or newer it installs the packages, then opens `http://localhost:8765`
  2. On first run the app shows a Setup checklist until the required steps are done, and the person can reopen it later
  3. Each step shows done or not done from real app state: CV and profile, career fields/location/salary, Reed API key, Gmail connection, job alerts, Google sign-in in the job browser, cover letter, saved answers
  4. Each step has plain step-by-step help and links: Reed API key signup and where to paste it, turning on Google 2-Step Verification and creating an App Password, setting up job alerts on LinkedIn, Indeed, CV-Library and Totaljobs sent to the connected Gmail
  5. Steps that need a page the app already has (Profile, Settings, Gmail connect, Google sign-in) link straight to it rather than duplicating it

**Plans:** 6/7 plans executed (07-07 is built; its human check is open)

Plans:
**Wave 1**
- [x] 07-01-PLAN.md — Tracer: GET /api/setup reports every step from real state (CV/profile, fields/location, Reed, Gmail, per-board alerts, lazily stored sign-in flag, cover letter, seed-aware answers), POST /api/setup/skip, SourceAuthError auth flag for D-21 warnings, cover letter on profile responses, criterion 1 reworded (D-03, D-12..D-21, D-25, D-26, D-30, D-31)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 07-02-PLAN.md — Tracer: Start.bat (Python probe, .venv, pip only on change, launch) with app.main() opening the browser after health and only a tab when already running; README.txt, .gitattributes CRLF, package.py zip (D-01..D-07, D-23, D-24, D-28)
- [x] 07-03-PLAN.md — Tracer: fresh install lands once on /setup behind a loading gate; Setup nav badge; the 8 steps with real-state statuses, intro and progress line; setup logic tests (D-08, D-09, D-12, D-14..D-21, D-27, D-29)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 07-04-PLAN.md — Tracer: rows expand to numbered help with links and Go to buttons; Skip for now, Edge/Chrome notice, error and done states, Setup CSS, 320px (D-10, D-13, D-17, D-22, D-26)

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 07-05-PLAN.md — Tracer: Go to lands on /settings#gmail focused; Back to Setup only after a Go to link, section ids and every deep-link target (D-11, D-26, D-29)

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 07-06-PLAN.md — Tracer: Profile Cover letter section saves through PUT /api/settings and marks step 7 done; full phase gate; Windows zip check superseded by 07-07 (D-22, D-25, D-30)

**Wave 6** *(blocked on Wave 5 completion)*
- [ ] 07-07-PLAN.md — Clone and run on Windows or macOS: Start.command, committed api/static with a staleness test, zip removed, README.md and docs, blocking Windows + Mac human check (D-32..D-37; human gate)

### Phase 8: Dashboard

**Goal**: The person sees how their search is going: weekly stats (found, queued, applied, dismissed this week vs last week, per source, average match score of applied jobs)
**Depends on**: Phase 7
**Requirements**: UI-03

**Plans:** 4/4 plans complete

Plans:
- [x] 08-01-PLAN.md — Tracer: status_events log written with every counted status change (undo deletes, worker applied logs, one-time backfill), two-week /api/stats with per-source and average score, all-time /api/questions?all=1 (wave 1)
- [x] 08-02-PLAN.md — Tracer: tested Dashboard wording lib (deltaLine, avgText/avgDelta, sourceRows, isEmpty, tile labels) (wave 1, parallel with 08-01)
- [x] 08-03-PLAN.md — Tracer: /dashboard page with the five This week tiles and their states, By job website table with progress bars, empty note, 320px layout (wave 2)
- [x] 08-04-PLAN.md — Tracer: Profile gaps on the Dashboard through the reused QuestionsBox, "Asked in" wording on both pages, demo data, phase gate and human check (wave 3); Profile gaps part removed 2026-12-17 (quick 261217-uq1)

### Phase 9: Adzuna Job Source

**Goal**: A person connects Adzuna from the Setup page in one place, sees it work, and picks companies to watch by clicking; Adzuna jobs then arrive ranked with the rest
**Depends on**: Phase 8
**Requirements**: ADZ-01, ADZ-02, ADZ-03, ADZ-04, ADZ-05, ADZ-06, ADZ-07
**Spec**: `.planning/phases/09-adzuna-job-source/09-SPEC.md` (draft, waiting for approval)
**Success Criteria** (what must be TRUE):
  1. Adzuna is connected on `/setup` without leaving the page, and wrong keys are never saved
  2. Adzuna jobs appear ranked in `GET /api/jobs`, with no duplicates after repeated polls
  3. Searches stay within 20 polls and 30 calls a day, across restarts
  4. Companies are added with one click, and their jobs rank higher from any source
  5. The app never fetches or fills an adzuna.co.uk page, and every Adzuna job carries the credit link

**Plans:** 0/3 plans executed

Plans:
- [ ] 09-01-PLAN.md — Real-key check, Adzuna search and rules, connect API, own timer and daily limits (wave 1; starts with a human step)
- [ ] 09-02-PLAN.md — Connect panel in Setup and Settings, Adzuna name and credit (wave 2)
- [ ] 09-03-PLAN.md — Company picker, company searches and scoring, human check (wave 3; human gate)

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 4.1 → 4.2 → 4.3 → 5 → 6 → 7 → 8 → 9

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Data, Scoring and First Source | 3/3 | Complete    | 2026-10-16 |
| 2. Watcher and More Sources | 4/4 | Complete    | 2026-10-21 |
| 3. Profile and Answers | 4/4 | Complete | 2026-10-23 |
| 4. Gmail Alerts and Job Details | 6/6 | Complete | 2026-11-18 |
| 4.1. Better LinkedIn and Indeed Ranking | 4/4 | Built, verification report missing | - |
| 4.2. UI Shell, Settings and Jobs List | 7/7 | Built, verification report missing | - |
| 4.3. Swipe View | 4/4 | Built, 2 quick human checks left | - |
| 5. Autofill Worker | 5/5 | Built, human demo left (05-UAT) | - |
| 6. Apply Queue API | 6/6 | Built, SuccessFactors retest left (06-UAT test 4) | - |
| 7. First-run Setup Guide | 6/7 | Built, real-machine check left (07-07 Task 4) | - |
| 8. Dashboard | 4/4 | Complete    | 2026-12-18 |
| 9. Adzuna Job Source | 0/3 | Planned, waiting for approval | - |
