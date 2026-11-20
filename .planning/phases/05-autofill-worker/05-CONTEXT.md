# Phase 5: Autofill Worker - Context

**Gathered:** 2026-11-20
**Status:** Ready for planning

<domain>
## Phase Boundary

Queued jobs get their application forms filled in a real, visible browser from the profile, saved answers, CV file and (if the form has the field) a cover letter. Each job ends as `ready` or `needs_input`, the person reviews in the tab and clicks Submit, and the app detects that, marks the job `applied` and learns the typed answers. Job boards (LinkedIn, Indeed, Reed, CV-Library, Totaljobs) only get an open tab plus a copy-paste panel. Requirements FILL-01..06.

Not in this phase: the queue listing / unanswered-questions / answer-fills-every-form / skip API (Phase 6, QUEUE-01..04) and any React page for the queue.

</domain>

<decisions>
## Implementation Decisions

### Browser window and logins
- **D-01:** One **visible** (headed) Edge/Chrome window; each application is a tab in it. The existing headless details path (Phase 4 D-14/D-15) stays as it is. Both run on the single Playwright thread.
- **D-02:** Logins persist through a dedicated browser profile folder under `api/data/` (gitignored with the DB), separate from the person's everyday browser so it can run while that browser is open. — **Reversibility:** reversible — a folder on disk, deleting it only logs the person out.
- **D-03:** If the person closes a job's tab (or the whole window) before Submit, that job goes back to `queued` and refills later. Skipping is the explicit way out (Phase 6).
- **D-04:** Autofill starts on its own: queuing a job is the trigger, and the window opens when the first job starts filling (PLAN.md "starts on its own").

### Reaching the form
- **D-05:** The job URL is usually a listing. The app clicks an obvious Apply / Apply now link or button (never anything Submit-like), then fills whatever form loads.
- **D-06:** If Apply opens a new tab or popup, that tab becomes the job's tab (same slot) and the listing tab is closed.
- **D-07:** Multi-page forms: the app fills every page that loads in the job's tab. It never clicks Next/Continue itself.
- **D-08:** Login or create-account wall: `needs_input` with reason "Log in to continue"; the tab stays open, and once the form appears the app fills it.
- **D-09:** No Apply button or form found within about 30 s: `needs_input` with "Couldn't find the application form"; tab stays open and the D-07 rule fills it if the person navigates to the form.
- **D-10:** Fields inside same-tab iframes are filled too (Greenhouse-style embeds).

### Filling rules
- **D-11:** Only empty fields are filled. Anything already filled (by the site or the person) is left alone.
- **D-12:** Native fields only: text, textarea, select, radio, checkbox, file. Custom JS widgets (React/Workday comboboxes) are outlined red and left for the person — mark with a `ponytail:` comment naming the ceiling and upgrade path.
- **D-13:** Outlines: red = not filled; amber = filled from a fuzzy (not exact) saved-answer match, worth a glance; no outline for exact/profile fills.
- **D-14:** `ready` when every **required** field is filled; unfilled optional fields are outlined red but don't block `ready`. Otherwise `needs_input`.
- **D-15:** Only required unfilled questions are recorded in `unanswered` (times_seen / last_seen), so the Phase 6 list stays short.
- **D-16:** Cover letter goes into cover-letter text areas only. A cover-letter **file** input is outlined red; no file is generated.
- **D-17:** No CV uploaded yet: the CV field is outlined red and blocks `ready` if required, with reason "Upload your CV on the Profile page". Other fields still fill.

### Job boards (copy-paste only)
- **D-18:** LinkedIn, Indeed, Reed, CV-Library and Totaljobs (the boards' own apply flows) are never filled. The app opens the page and shows the copy-paste panel (D-25). Only company / ATS sites (Greenhouse, Lever, Workday, company pages) are filled. — Extends FILL-06 (which names only linkedin.com and indeed.com) to every job board on terms grounds; user-decided.
- **D-19:** A job-board job's status is `needs_input` with reason "Job board: copy answers from the panel". It counts against the tab cap.

### Submit detection and learning
- **D-20:** `applied` is set on a final submit: a form submit or a click on a button whose text looks like Submit / Send / Apply, not Next / Continue / Save. Next-style clicks just lead into D-07. The app never clicks Submit (project rule).
- **D-21:** Script-only submits (SPAs) may be missed; accepted, the in-tab bar's "Mark as applied" covers it — `ponytail:` limit.
- **D-22:** On submit, capture what the person typed into red fields plus edits to amber fields, through the existing save-blocking rule (Phase 3 D-12: company name or > 300 chars → not saved).
- **D-23:** A captured answer that differs from the saved one replaces it (newest wins).
- **D-24:** After submit the tab stays open (the person sees the confirmation), the job is `applied`, its slot frees straight away so the next queued job starts, and the old tab is no longer tracked.

### In-tab bar
- **D-25:** A small fixed bar is injected into every job tab: job title, status/reason, "Save my answers" (PLAN.md backup) and "Mark as applied". On job-board tabs it expands into the copy-paste panel: profile fields, saved answers and the filled cover letter, each with a Copy button. The bar only reads the page; it never types into or clicks the site's own controls.

### Cap and restarts
- **D-26:** Up to N job tabs at once (default 5, a setting per FILL-04); filled and job-board tabs both count. The next queued job starts as soon as one is applied, closed or skipped.
- **D-27:** On app start, jobs left as `filling` / `ready` / `needs_input` go back to `queued` and refill automatically; `applied` and `skipped` are untouched. — **Reversibility:** reversible — a start-up UPDATE, no schema change.

### Claude's Discretion
- How the needs_input reason is stored (new column via the guarded `ALTER TABLE` pattern from Phase 4 D-17, or derived) and how it reaches `GET /api/jobs`.
- The cap setting's name and validation range; the Apply-button and submit-button word lists; the "required" detection (attribute, aria-required, asterisk in label).
- How the single Playwright thread interleaves queued tasks with pumping page events for open tabs (the current `_run` blocks on `q.get()`).
- Fixture forms (`api/tests/form_a.html`, `form_b.html` per PLAN.md) and how the end-of-phase human check runs.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Design and requirements
- `PLAN.md` §"Apply queue (the app works through it)" — original autofill design: 5 tabs, keyword map, `find_answer`, cover letter only if field exists, outlines, `expose_binding` submit listener, Save my answers, 300-char/company rule, LinkedIn/Indeed copy-paste
- `PLAN.md` §"Known limits" and §"Verification" (Form A / Form B fixture scenario)
- `.planning/REQUIREMENTS.md` — FILL-01..06 (this phase), QUEUE-01..04 (Phase 6 boundary)
- `.planning/ROADMAP.md` §"Phase 5: Autofill Worker" — success criteria

### Prior decisions this phase builds on
- `.planning/phases/03-profile-and-answers/03-CONTEXT.md` — D-01 profile fields, D-03 kept CV file, D-10/D-11 `find_answer` and option mapping, D-12 save-blocking rule, D-15..D-17 cover letter
- `.planning/phases/04-gmail-alerts-and-job-details/04-CONTEXT.md` — D-14 single Playwright thread + `queue.Queue`, D-15 installed Edge/Chrome, D-17 guarded `ALTER TABLE` pattern, D-18 LinkedIn/Indeed never automated

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `api/browser.py`: `submit(fn)` runs `fn(playwright)` on the one browser thread; `CHANNELS`, `launch_headless`, `BrowserUnavailable`, `_guard` / `core.fetchable` URL guard. Autofill extends this thread (Phase 4 D-14), using a persistent headed context for D-01/D-02.
- `api/db.py`: `STATUSES` already has `queued → filling → ready | needs_input → applied | skipped`; `set_status`, `get_profile`, `list_answers`, `find_answer(conn, label, options)`, `save_answer`, `cv_dir()` / kept CV file lookup, `unanswered` table, `DEFAULTS` settings dict.
- `api/core.py`: `find_answer`, `normalise`, `answer_block_reason(question, answer, company)` (D-22), `cover_letter(profile, job, template)`.

### Established Patterns
- Settings are a flat typed dict (`db.DEFAULTS`) validated on `PUT /api/settings`; the tab cap joins it.
- Schema changes are idempotent guarded `ALTER TABLE ... ADD COLUMN` in `init_db` (no migrations).
- Background work is daemon threads started from Flask; tests use fakes for Playwright plus `JOBHELPER_DB` temp DBs (`api/test_details.py`, `api/test_watcher.py`).
- `ponytail:` comments mark deliberate ceilings.

### Integration Points
- `POST /api/jobs/<id>/queue` (existing) is the trigger that wakes the autofill worker.
- App start-up (`app.py`) gets the D-27 reset and starts the worker.
- `GET /api/jobs?status=...` exposes the new statuses; Phase 6 builds `/api/queue` on top.

</code_context>

<specifics>
## Specific Ideas

- PLAN.md verification scenario is the acceptance shape: Form A (no cover-letter field) → no cover letter, *Needs your input: visa sponsorship*; Form B (differently worded visa question + cover-letter box) → *Ready to submit*; submitting a fixture marks it applied; nothing is ever auto-submitted.

</specifics>

<deferred>
## Deferred Ideas

- A Skip button on the in-tab bar — skipping is QUEUE-04 (Phase 6); revisit there.
- Generating cover-letter files for file-upload fields (D-16) and filling custom JS widgets (D-12) — upgrade paths if too many jobs land in needs_input.
- A queue UI page — no roadmap phase covers it yet (Phase 6 is API only); worth adding after Phase 6.

</deferred>

---

*Phase: 05-autofill-worker*
*Context gathered: 2026-11-20*
