---
phase: 09-adzuna-job-source
plan: 01
subsystem: api
tags: [adzuna, sources, watcher, flask, sqlite]
requires: []
provides:
  - "sources.adzuna_get / fetch_adzuna: the only Adzuna caller, details-link URLs, keys scrubbed from errors"
  - "db.adzuna_keys / adzuna_spend: raw-row keys and an atomic daily call count"
  - "watcher._tick_adzuna: own persisted timer, 20 searches a day for polls, 30 calls a day in all"
  - "GET/PUT/DELETE /api/adzuna and the 'adzuna' step in GET /api/setup"
affects: [09-02, 09-03]
tech-stack:
  added: []
  patterns: ["raw settings rows for secrets (like gmail_address)", "own wake event and tick per slow source (like Gmail)"]
key-files:
  created: [.planning/phases/09-adzuna-job-source/COVERAGE.md]
  modified: [api/sources.py, api/core.py, api/db.py, api/watcher.py, api/app.py, api/setup_state.py, api/test_core.py, api/test_watcher.py, api/test_api.py, api/test_details.py, api/test_setup.py, api/test_ui_smoke.py]
key-decisions:
  - "Stored link is https://www.adzuna.co.uk/jobs/details/<digits id>; redirect_url is never read"
  - "Other-source dedupe looks only at rows whose source is not adzuna"
  - "PUT /api/adzuna with no career field still connects: it searches without a job title (changed in review)"
metrics:
  duration: not measured
  completed: 2026-12-21
status: complete
commits: 0
plan_head_before: 2bbb09379e6e424930829e35ac76932e449f5227
plan_head_after: 2bbb09379e6e424930829e35ac76932e449f5227
actuals:
  tokens: 13800   # chars/4 over the api/ diff plus COVERAGE.md
  tasks: 2        # Task 1 (checkpoint) was done by the owner before this run
  commits: 0      # by instruction: nothing was committed
---

# Phase 9 Plan 01: Adzuna API side Summary

**Adzuna works end to end through the API (connect with a live check, search, rank, own timer, daily limits), with no UI.**

**The work is NOT committed.** The orchestrator told this run not to stage or commit anything, so `commits: 0` is true and all changes
sit unstaged in the working tree for the owner to review. Task 1 (the human checkpoint) was finished before this run.

## What was built

**Task 2: fetch and the app's existing rules**
- `sources.adzuna_get(path, keys, params)` is the only caller. 401/403 give `SourceAuthError("Adzuna rejected the ID or key")`, 429 gives
  `SourceError("Adzuna says today's free searches are used up")`, anything else `SourceError("Adzuna fetch failed: ...")` from the exception
  text with both keys replaced by `***` in case an exception quotes the link. It asks for JSON with an `Accept` header (what the probe used).
- `sources.fetch_adzuna(fields, keys, location, min_salary)`: one search per field (`results_per_page=50`, `sort_by=date`, `max_days_old=30`;
  `where`+`distance=25` with a location; `salary_min`+`salary_include_unknown=1` with a minimum). The old `_adzuna_type` and predicted-salary
  blanking are back. The stored link is built from the ad's `id` and an id that is not plain `[0-9]+` skips the ad. `redirect_url` is never read.
- `core.py`: "adzuna" added to `NEVER_FETCH_SOURCES`/`BOARD_SOURCES` and "adzuna.co.uk" to `NEVER_FETCH_DOMAINS`/`BOARD_DOMAINS`; comments updated;
  `PARTIAL_CON` is now "Only a short snippet — paste the description for a full score".
- `db.py`: "adzuna" in `UNCHECKABLE` (30-day expiry, never asked), with the SQL placeholders built from its length. `insert_jobs` skips an Adzuna
  job when a row from the last 30 days has the same `core.dedupe_key` and shares a location word, or either side has no location.

**Task 3: connect, timer, daily limit**
- `db.adzuna_keys(conn)` returns `(id, key)` or `None`; rows are raw and JSON-quoted. `db.adzuna_spend(conn, n, limit)` uses `BEGIN IMMEDIATE`,
  checked with 8 threads (exactly 30 of 80 spends pass) and on Python 3.12 for the database part.
- `watcher`: `ADZUNA_WAKE`, the five constants from the plan, "adzuna" in `ALL_SOURCES` but not `API_SOURCES`, `_adzuna_fetch` (spend, fetch, set
  `adzuna_next_poll` in a `finally`), `_tick_adzuna()` in `_loop` with its own try/except. Refused spend sends nothing and warns; more than 20 fields
  runs the first 20 and warns; a failure retries in 60 minutes; a rejected key waits the normal time.
- `app.py`: `GET/PUT/DELETE /api/adzuna`; `PUT /api/settings` wakes Adzuna only when `career_fields`, `location` or `min_salary` differ from before.
- `setup_state.py`: `{"id": "adzuna", "required": False, ...}` straight after "reed".
- `COVERAGE.md` for this phase; `gsd-tools check api-coverage.verify-pre` reports `"passed": true` (21 capabilities, 7 INTEGRATE, 14 OPT-OUT).

## Test results (final run, all in parallel, Python 3.9)

| Suite | Exit | Result | Baseline |
|---|---|---|---|
| core | 0 | 87 tests | 86 |
| watcher | 0 | 40 tests | 20 |
| details | 0 | 61 tests | 59 |
| api | 0 | 92 tests | 81 |
| gmail | 0 | 51 tests | 51 |
| setup | 0 | 15 tests | 15 |
| autofill (not in the plan, run because `BOARD_*` changed) | 0 | 83 tests | n/a |
| coverage gate | 0 | passed: true | n/a |

Run on their own, outside the plan: `test_ui_smoke` `test_jobs_cards_and_details` passes (exit 0). `test_setup_rows`, `test_setup_states` and
the other Setup tests FAIL, see below.

## Deviations from Plan

1. **[Rule 1 - Bug] Dedupe ignores Adzuna's own rows.** The plan says "a row from the last 30 days has the same dedupe_key". Read literally, a
   council posting 59 jobs titled "Teaching Assistant" in one town would keep only the first. The spec and the plan's own truth say "from another
   source", so the lookup is `source != 'adzuna'`. Two Adzuna ads with the same title, company and town are two rows.
2. **`PUT /api/adzuna` with no career field.** First built as a 400. Changed in review: it searches without `what` and returns `field: ""`,
   because plan 09-02 has wording for connecting before a career field is chosen. Not tried against the real API.
3. **[Rule 1] Updated one literal in `api/test_ui_smoke.py`** (not in the plan's file list): the old "Only the alert snippet" text became
   `core.PARTIAL_CON`'s new text. That test passes now.
4. **`Accept: application/json` header instead of the old `content-type` query parameter.** The probe used the header with a real key; the old
   parameter was never verified.
5. **`adzuna_keys` returns a tuple or `None`; `fetch_adzuna` and `adzuna_get` take that tuple** as `keys`, instead of two separate arguments.
6. **`http.client.HTTPException` is also caught in `adzuna_get`**, because it is not an `OSError` and its text can quote the link.

## Needs a decision or fix elsewhere

- **Fixed in review: Adzuna jobs always count as short.** Adzuna cuts descriptions at 500 characters, which the app read as long enough.
  `core.is_short` now covers `is_partial` and `details_plan`, so these ads get the Reed lookup, then the paste box, as ADZ-06 asks.
- **The live Setup page breaks until plan 09-02 lands.** `GET /api/setup` now has a 9th step, "adzuna". `ui/src/components/SetupStep.tsx` reads
  `HELP[step.id]` and then `h.lead`, which is undefined for "adzuna", so the page cannot render its steps. `test_ui_smoke` `test_setup_rows`,
  `test_setup_states`, `test_setup_redirect`, `test_setup_deeplink`, `test_back_to_setup` and `test_setup_layout_320` fail (I ran those; the crash
  cause is read from the code, not separately proven). Do not release 09-01 without 09-02. Also in `ui/`, for 09-02: `StepId` in `api.ts`, the
  sources list in `SourceStatus.tsx`, "(step 4)" wording, and the tooltip "Scored on the alert snippet only" in `PartialInfoBadge.tsx`.
- **`/api/fetch` and the sources list** now include "adzuna" in `by_source`/`errors`/STATUS when connected. The UI does not list it yet.

## Not verified

- No live Adzuna call was made. The `Accept` header, `distance`, `max_days_old`, `salary_include_unknown` and the `count` field in the response
  were checked only against the plan, the old adapter and the probe script, not against a live answer.
- `COVERAGE.md` rows for endpoints other than search, `company` and `top_companies` come from the spec's description of the endpoint reference,
  not from re-reading it.
- The allowance figure is still unconfirmed; the limits are the plan's constants in `watcher.py`.
- Python 3.12 was not run for the whole suite (its packages are not installed). Only the database part (`adzuna_spend` under 8 threads, `adzuna_keys`)
  was run on 3.12.15.

## Known Stubs

None.

## Threat Flags

None beyond the plan: new routes `GET/PUT/DELETE /api/adzuna` sit behind the existing local-only check (tested), and keys are stored only in raw
settings rows that `GET /api/settings` cannot return.

## Self-Check: PASSED

All twelve changed `api/` files and `COVERAGE.md` exist; the six plan suites and the coverage gate were run after the last code change. No commit
hashes to check, by instruction.
