---
quick_id: 261221-dst
slug: distance-scoring
status: complete
commits: 0
plan_head_before: 7ec41f2
plan_head_after: 7ec41f2
completed: 2026-12-21
---

# Score jobs by distance: Summary

**THE WORK IS NOT COMMITTED.** Everything is in the working tree, unstaged, for the owner to review and commit. `commits: 0` is
true: nothing was staged, committed, stashed or reset. `plan_head_after` equals `plan_head_before` for the same reason.

Jobs now gain or lose points for straight-line distance between the Location setting and the job's place. The places come from
postcodes.io, are saved forever in a new `places` table, and are looked up one at a time (0.5 s apart) by the details worker.

## What was built

- `api/core.py`: `place_key`, `place_kind`, `exact_hits`, `miles` (no network); `score` adds the band points and the pro/con text,
  skipped for `remote == "Remote"` and when `job["miles"]` is missing or None. The "salary is the heaviest rule" comments now say
  "salary and distance".
- `api/db.py`: table `places(name PRIMARY KEY, hits)` in `SCHEMA` (so an old database gets it on start), `save_place`, `placer`
  (job -> copy with `miles`, each place read at most once per call, used at all three `core.score` calls), `missing_place`.
- `api/sources.py`: `lookup_place(key)`: postcodes.io `/places`, `/postcodes/<full>`, `/outcodes/<outward>`. 404 or no match is `[]`,
  anything else wrong is `SourceError`. The place is URL-encoded and capped at 60 characters.
- `api/watcher.py`: `_places_step` (person's own place first, then those of new, non-remote jobs; re-score once when none is
  missing; 30-minute wait after a failure), called first in `_details_loop`.
- `api/app.py`: a changed Location also sets `DETAILS_WAKE`; an unchanged save does not.
- `ui/src/pages/Settings.tsx` and `api/static`: the Location hint gains the new sentence; UI rebuilt.

## Tests

New: core +14 (101), watcher +11 (51), api +8 (100). details 61, gmail 51, setup 15, browser 70 and UI unit 141 keep their counts.
Existing tests changed: only additions or guards (see the report). `miles` is asserted never stored and never returned by `/api/jobs`.

## Deviations from Plan

- `core.miles` takes the person's Location text as a fourth argument (`miles(home_hits, job_hits, job_location, home_location)`):
  exact name matching needs the key for the person's own place too.
- The "text says London" filter also applies to the person's own place, and not to postcode keys (an outward code has no region).
- `db.missing_place` returns "" when postcodes.io does not know the person's own place (no job's distance could be worked out, so
  no job places are asked for).
- The place step runs before the description step and the loop sleeps 0.5 s after each lookup, so descriptions wait while places
  are looked up. A failure also re-scores once what was saved before it.
- `place_key` drops bracketed text and takes the first non-empty comma part; over 60 characters it is "" (nothing to look up).
- Added guards so no test can reach postcodes.io: `REAL_GET_JSON` in `test_details.py` and `fake_get_json` in `test_ui_smoke.py`.

## Known limits

- `_places_dirty` is in memory: a restart between the last lookup and the re-score leaves those scores until the next settings or
  profile save (`# ponytail:` comment in `watcher.py`).
- Changing Location does not clear a running 30-minute wait after a failed lookup.

## Self-Check: PASSED

All files named above exist; no commits were made by design.
