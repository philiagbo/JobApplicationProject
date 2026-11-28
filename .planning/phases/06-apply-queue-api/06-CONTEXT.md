# Phase 6: Apply Queue API - Context

**Gathered:** 2026-11-21
**Status:** Ready for planning

<domain>
## Phase Boundary

The person manages the Apply queue: `GET /api/queue` lists queued jobs and survives restarts (QUEUE-01), unanswered questions are listed across the queue most-seen first (QUEUE-02), answering one saves it and fills every open form that asks it (QUEUE-03), and a job can be skipped (QUEUE-04).

Added to this phase by the person (2026-11-21):
- An **Apply queue page** in the UI at the existing `/queue` nav placeholder.
- **Autofill no longer opens tabs on its own.** Tabs open only when a job is freshly queued from the Jobs page, or when the person clicks "Continue applying". This reverses Phase 5 D-03, D-26 (auto-start of the next job) and D-27.

</domain>

<decisions>
## Implementation Decisions

### When tabs open (supersedes Phase 5 D-03, D-04 in part, D-24 last clause, D-26 last sentence, D-27)
- **D-01:** Queueing a job from the Jobs page opens its tab straight away (the person's choice). If the sign-in window is open, it opens as soon as sign-in closes. Boundary (planning, 2026-11-22): if Edge/Chrome cannot start at all, the job stays Waiting and a Continue applying click is the retry.
- **D-02:** A job whose tab is closed before Submit (tab or whole window) does NOT reopen. It stays in the queue as "Waiting" until the person clicks Continue applying. No cooldown is needed any more.
- **D-03:** On app start, jobs left as `filling` / `ready` / `needs_input` become "Waiting" and do NOT reopen. — **Reversibility:** reversible — start-up behaviour only.
- **D-04:** Autofill never opens a tab except for D-01 and D-05. In particular, freeing a tab (applied, closed, skipped) does not start the next queued job.
- **D-05:** "Continue applying" opens that job's tab. If its tab is already open, bring that tab to the front instead of opening a second one.

### Tab limit
- **D-06:** If the tab limit (autofill_tabs, default 5) is full when a job is queued, the job waits in the queue as "Waiting" for a click. It does not open later by itself.
- **D-07:** A Continue applying click always opens the job, even past the limit. The limit only governs D-01 openings.

### Apply queue page
- **D-08:** Two groups: "Open now" first (jobs with an open tab, each with its status/reason, e.g. "Ready to submit", "Needs your input: Do you require visa sponsorship?", "Job board: copy answers from the panel"), then "Waiting" (no tab).
- **D-09:** Row buttons: Continue applying, Skip, Mark as applied. No "open listing in normal browser" button.
- **D-10:** The page polls every few seconds (reuse the existing `usePoll` pattern) so statuses and removals show without a reload.
- **D-11:** Applied and skipped jobs leave the page. Applied history belongs to the later Dashboard page.

### Unanswered questions
- **D-12:** A "Questions to answer" box at the top of the Apply queue page, most-asked first (QUEUE-02).
- **D-13:** Answering saves the answer for all future forms (existing answers store and matching) AND types it into every open tab that asks that question (QUEUE-03). Waiting jobs use it when continued.
- **D-14:** If the form offered choices (dropdown, radio, Yes/No), the box offers the same choices; otherwise a text box. This needs the options recorded alongside the unanswered question.

### Skip
- **D-15:** Skip on a job with an open tab closes the tab and drops the job from the queue (status `skipped`).
- **D-16:** Undo is a short "Skipped. Undo" toast right after, like the Jobs page's dismiss undo. No skipped list.

### Claude's Discretion
- API shape for the new actions (e.g. `POST /api/queue/<id>/open`, skip and applied endpoints), how "open" vs "waiting" is derived (live slot membership vs a stored flag), and how an answer is pushed into open tabs on the browser thread.
- Exact wording, empty states, and layout details, following the existing pages.
- Whether `waiting` is a new status value or `queued` simply means waiting; keep the change to `db.STATUSES` minimal and consistent with the weekly stats that read `status_changed_at`.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Scope and requirements
- `.planning/ROADMAP.md` §Phase 6 — goal and success criteria
- `.planning/REQUIREMENTS.md` — QUEUE-01..04
- `.planning/PROJECT.md` — core value: the app never clicks Submit

### Prior decisions this phase changes or builds on
- `.planning/phases/05-autofill-worker/05-CONTEXT.md` — D-03, D-04, D-24, D-26, D-27 (superseded here as listed above); D-18/D-19 job boards; D-20..D-23 submit detection and captured answers; D-25 in-tab bar; D-26 tab cap
- `.planning/phases/03-profile-and-answers/03-CONTEXT.md` — D-10/D-11 `find_answer` and option mapping, D-12 save-blocking rule

### Recent quick tasks that changed autofill (read their SUMMARYs)
- `.planning/quick/261121-psv-autofill-window-via-cdp-connect-so-googl/261121-psv-SUMMARY.md` — browser launched normally and attached over CDP
- `.planning/quick/261121-qy7-sign-in-to-google-button-one-off-plain-c/261121-qy7-SUMMARY.md` — Google sign-in pause (autofill must stay paused while it is open)
- `.planning/quick/261121-slu-board-tab-popup-to-employer-site-becomes/261121-slu-SUMMARY.md` — board popup adoption and fall-back

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `api/autofill.py`: `slots`/`PAGES` (open tabs), `_start` (claims up to the cap: this is where D-04/D-06 change), `_lost_context` / `_reap` / `_requeue` + `COOLDOWN` (D-02 change), `_flush`, `_on_call` "applied" op, `_close`.
- `api/db.py`: `STATUSES`, `FILL_STATUSES`, `reset_fill` (D-03 change), `claim_next` / `next_queued_id`, `set_status` (queue/undo actions), `record_unanswered` + `unanswered` table (needs options for D-14), `save_answer`, `find_answer`.
- `api/app.py`: `POST /api/jobs/<id>/<dismiss|queue|undo>` (queue wakes autofill), `local_only` guard on POSTs.
- UI: `usePoll`, `request`, `UndoToast`, `useJobActions` (undo pattern), `Placeholder` for `/queue` in `App.tsx`, `EmptyStates`.

### Established Patterns
- All Playwright calls run on the one browser thread via `browser.submit`; event handlers only record (Phase 5 Pitfall 1).
- Flask errors are `{"error": ...}` with a 4xx/5xx status.
- UI pages poll; tests are `node --test` units plus `api/test_ui_smoke.py`.

### Integration Points
- Bring-to-front for D-05 is `page.bring_to_front()` on the browser thread.
- Filling an answer into open tabs for D-13 reuses the existing fill pass (re-plan open slots after the answer is saved).

</code_context>

<deferred>
## Deferred Ideas

- Applied history / progress list → Dashboard page (later).
- "Open the listing in my normal browser" button → not wanted now.

</deferred>
