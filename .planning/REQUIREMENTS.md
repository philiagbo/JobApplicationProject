# Requirements: Job Helper

**Defined:** 2026-09-29
**Core Value:** Surface well-ranked jobs and pre-fill applications so the person only reviews and submits. The app never clicks Submit.

## v1 Requirements

Scope: the API (Flask, SQLite, background threads). UI pages come after. Built bottom-up: pure logic before threads and Playwright.

### Data & Jobs API

- [x] **DATA-01**: SQLite schema is created on startup with `jobs`, `answers`, `unanswered` and `settings` tables
- [x] **DATA-02**: `GET /api/jobs` returns jobs sorted by score, highest first
- [x] **DATA-03**: `POST /api/jobs/<id>/dismiss`, `/queue` and `/undo` change a job's status and record `status_changed_at`
- [x] **DATA-04**: `GET` and `PUT /api/settings` read and save career fields, excluded words, minimum salary, location, API keys and poll intervals
- [x] **DATA-05**: `GET /api/stats` returns weekly counts of jobs found, queued, applied and dismissed, with per-source breakdown
- [x] **DATA-06**: API errors return an `{"error": ...}` body with a 4xx/5xx status, never 200

### Scoring

- [x] **SCORE-01**: `normalise` turns a question or label into a stable lookup key
- [x] **SCORE-02**: `score(job, settings, profile)` returns a score plus pros and cons from rules (salary vs minimum, remote, CV skills matched, title matches a field, excluded words, experience gap)
- [x] **SCORE-03**: `summarize` extracts salary, type, remote status, years of experience and up to 3 "what you'd do" and 3 "what they want" bullets
- [x] **SCORE-04**: `python test_core.py` covers the salary regex, score ordering, pros/cons and excluded words

### Sources & Watcher

- [x] **SRC-01**: `fetch_remotive` returns jobs with no API key
- [x] **SRC-02**: New jobs are inserted deduplicated by URL and scored on insert
- [x] **SRC-03**: `fetch_reed` returns jobs using the key saved in settings
- [x] **WATCH-01**: A watcher thread polls the APIs on the configured interval and keeps running after a source fails
- [x] **WATCH-02**: Poll intervals (Gmail 5 min, APIs 60 min by default) are read from settings

### Profile & Answers

- [x] **PROF-01**: CV upload (PDF or DOCX) pre-fills name, email, phone, LinkedIn and skills
- [x] **PROF-02**: `/api/answers` supports list, create, edit and delete of saved answers
- [x] **PROF-03**: `find_answer` matches a label by exact then fuzzy (≥ 0.85) lookup and maps the answer onto dropdown or radio options
- [x] **PROF-04**: Answers that mention the company name or exceed 300 characters are not saved
- [x] **PROF-05**: `cover_letter` fills an editable template from the profile and job

### Gmail Alerts & Job Details

- [x] **GMAIL-01**: `fetch_gmail_alerts` reads job-alert emails over IMAP using credentials from `keyring`
- [x] **GMAIL-02**: Separate parsers handle LinkedIn, Indeed, CV-Library and Totaljobs alerts, each tested against a saved sample email
- [x] **DETAIL-01**: `fetch_details` reads the JSON-LD `JobPosting` block, else the largest text block on the page
- [x] **DETAIL-02**: If a page is blocked, retry once in Playwright, then mark it "open listing to read"; never attempt CAPTCHAs

### Autofill

- [x] **FILL-01**: One dedicated Playwright thread, fed by a `queue.Queue`, runs all browser work
- [x] **FILL-02**: A form is filled from the profile, saved answers and (if the form has the field) a cover letter, tested on local fixture forms
- [x] **FILL-03**: Each job ends as `ready` or `needs_input`, with unknown fields outlined
- [x] **FILL-04**: Up to 5 applications fill at once, each in its own tab, and the cap is a setting
- [x] **FILL-05**: Submit is detected by a listener, the job becomes `applied`, and typed answers are captured; the app never clicks Submit
- [x] **FILL-06**: On linkedin.com and indeed.com the app opens the page and shows copy-paste answers instead of filling

### Apply Queue API

- [x] **QUEUE-01**: `GET /api/queue` lists queued jobs with status, and the queue survives restarts
- [x] **QUEUE-02**: The API lists unique unanswered questions across the queue, ordered by how often they were seen
- [x] **QUEUE-03**: Answering a question saves it and fills it in every open form that asks it
- [x] **QUEUE-04**: A job can be skipped to drop it from the queue

## v2 Requirements

### UI

- **UI-01**: Jobs page with swipe and list views, filter chips and Undo toast
- **UI-02**: Apply queue page with per-job Review & submit
- **UI-03**: Dashboard with weekly stats (profile gaps dropped 2026-12-17: unanswered questions stay on the Apply queue)
- **UI-04**: Profile and Settings pages
- **UI-05**: `Start.bat`, `README.txt` and a pre-built UI bundle for the Windows PC

### Adzuna (Phase 9, details in 09-SPEC.md)

- [ ] **ADZ-01**: Adzuna is connected entirely inside the Setup step, with the same panel in Settings
- [ ] **ADZ-02**: Pasted values are sorted into the right boxes and tested live before they are saved
- [ ] **ADZ-03**: Adzuna jobs are fetched, scored and deduplicated
- [ ] **ADZ-04**: Adzuna has its own timer and daily limits that survive a restart
- [ ] **ADZ-05**: Companies to watch are picked from suggestions or added by a checked name
- [ ] **ADZ-06**: Adzuna pages are never fetched or filled; existing lookup, expiry and duplicate rules apply
- [ ] **ADZ-07**: Every Adzuna job carries the credit link, and the keys never leave the database except to Adzuna

## Out of Scope

| Feature | Reason |
|---------|--------|
| AI scoring, summaries or cover letters | Rules and templates in v1; one function each so a model can replace them later |
| Clicking Submit | The person always submits |
| Filling LinkedIn/Indeed forms | Breaks their terms |
| CAPTCHA bypass | Never attempted |
| Greenhouse/Lever feeds, notifications, outcome tracker | Deferred |
| Hosted multi-user deployment | Local, single user |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| DATA-01 | Phase 1 | Complete |
| DATA-02 | Phase 1 | Complete |
| DATA-03 | Phase 1 | Complete |
| DATA-04 | Phase 1 | Complete |
| DATA-05 | Phase 1 | Complete |
| DATA-06 | Phase 1 | Complete |
| SCORE-01 | Phase 1 | Complete |
| SCORE-02 | Phase 1 | Complete |
| SCORE-03 | Phase 1 | Complete |
| SCORE-04 | Phase 1 | Complete |
| SRC-01 | Phase 1 | Complete |
| SRC-02 | Phase 1 | Complete |
| SRC-03 | Phase 2 | Complete |
| WATCH-01 | Phase 2 | Complete |
| WATCH-02 | Phase 2 | Complete |
| PROF-01 | Phase 3 | Complete |
| PROF-02 | Phase 3 | Complete |
| PROF-03 | Phase 3 | Complete |
| PROF-04 | Phase 3 | Complete |
| PROF-05 | Phase 3 | Complete |
| GMAIL-01 | Phase 4 | Complete |
| GMAIL-02 | Phase 4 | Complete |
| DETAIL-01 | Phase 4 | Complete |
| DETAIL-02 | Phase 4 | Complete |
| FILL-01 | Phase 5 | Complete |
| FILL-02 | Phase 5 | Complete |
| FILL-03 | Phase 5 | Complete |
| FILL-04 | Phase 5 | Complete |
| FILL-05 | Phase 5 | Complete |
| FILL-06 | Phase 5 | Complete |
| QUEUE-01 | Phase 6 | Complete |
| QUEUE-02 | Phase 6 | Complete |
| QUEUE-03 | Phase 6 | Complete |
| QUEUE-04 | Phase 6 | Complete |

**Coverage:**
- v1 requirements: 34 total
- Mapped to phases: 34
- Unmapped: 0 ✓

---
*Requirements defined: 2026-09-29*
*Last updated: 2026-09-29 after roadmap creation (v1 total corrected from 33 to 34)*
