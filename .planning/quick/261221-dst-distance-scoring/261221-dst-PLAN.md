---
quick_id: 261221-dst
slug: distance-scoring
type: quick
created: 2026-12-21
files_modified: [api/core.py, api/db.py, api/sources.py, api/watcher.py, api/app.py, api/test_core.py, api/test_details.py, api/test_api.py, api/test_watcher.py, ui/src/pages/Settings.tsx, api/static, api/test_ui_smoke.py]
---

# Score jobs by distance

**Problem.** `core.score` ignores location. Pay (+30) and a title match (+15) take a job from 50 to 95, so a job in Dartford scores 100 for
someone in London. Points and the lookup service were agreed with the owner on 2026-12-21.

## Rules

Straight-line miles between the person's Location setting and the job's place.

| Distance | Points | Text |
|---|---|---|
| up to 5 miles | +10 | pro "Close to you: 3 miles" |
| over 5, up to 10 | -5 | con "8 miles away" |
| over 10, up to 15 | -15 | con "11 miles away" |
| over 15 | -30 | con "16 miles away" |
| `remote` is "Remote" | 0 | nothing |
| not known | 0 | nothing |

Whole miles, "under 1 mile" below 1, "1 mile" singular. Choose the band from the exact distance, not the rounded one. Hybrid counts in full.

**Not known** means: no Location set, no job location, a place postcodes.io does not have, not looked up yet, or a whole city within 15 miles of
the person (an ad saying only "London" does not say where in London). A whole city further away does count: Manchester is far from Leeds.

## postcodes.io (checked 2026-12-21, no key)

- `GET https://api.postcodes.io/postcodes/EC3R8EE` gives `result.latitude`, `longitude`, `region`. Unknown gives HTTP 404.
- `GET /outcodes/EC3R` gives latitude and longitude, no region. Unknown gives 404.
- `GET /places?q=Harrow&limit=100` gives a list of `name_1`, `name_2`, `local_type` ("City", "Town", "Village", ...), `region`, `latitude`,
  `longitude`. It also returns partial matches ("Little London" for London). No match gives an empty list.
- "Canary Wharf", "White City", "South East London" and "United Kingdom" give nothing. "The City" gives a village in Buckinghamshire.

Send only the place itself, never a job title, company, link or anything else about the person.

## Design

- **core.py**, no network: 
  - `place_key(location)`: a full or outward postcode found in the text (with or without its space), else the first comma part, normalised. "" when there
    is nothing to look up.
  - `miles(home_hits, job_hits, job_location)`: applies the rules above to saved hits. Only names that match exactly (`name_1` or `name_2`,
    normalised) count. For the person's own place prefer City, then Town, then the first. For a job take the hit nearest the person. If the job's text
    has the word "London", drop hits whose region is not "London": this is what stops "The City, Central London" matching Buckinghamshire.
  - `score` reads `job.get("miles")` and adds the points and text. It stays a pure function. Correct its "salary is the heaviest rule" comments.
- **db.py**: table `places(name TEXT PRIMARY KEY, hits TEXT NOT NULL)`, created like the others so an existing database gets it. One helper sets
  `miles` on a job from this table. Use it at all three `core.score` calls: `insert_jobs`, `rescore_new` and `_rewrite`. Load what is needed once per
  call, not once per job. `miles` must not be stored in `jobs` or returned by `GET /api/jobs`.
- **sources.py**: `lookup_place(key)` returns the hits. A 404 or no match returns `[]`, which is saved so it is never asked again. Any other
  failure raises `SourceError`.
- **watcher.py**: a step in the details worker looks up one missing place at a time: the person's own first, then those of new jobs that are not
  remote. Half a second between requests. When none are missing, re-score new jobs once. After a failure wait 30 minutes and carry on with everything else. A place must
  never be asked for twice while the app runs or after a restart. Nothing is looked up when Location is empty.
- **app.py**: a changed Location already re-scores; make it also wake the worker. An unchanged save must not.
- **Settings.tsx**: the Location hint gains "Jobs closer to it score higher. Distances come from postcodes.io." Rebuild the UI.

## Tests

Tests first. Fake the network. Cover: every band and both sides of each edge; the remote, city and unknown rules; Manchester seen from Leeds; "The City, Central
London"; an ambiguous "Newport"; postcodes with and without a space, inside longer text; "Leeds" as the person's own place is the city, not the village in Kent;
a Dartford job that scored 100 now scoring 70; 404 remembered; failure retried later and other work still running; one request per distinct place; only
the place in the request; an old database without the table; changing Location re-scores.

## Not included

Travel time, a distance slider, jobs outside the UK, and a filter that hides far jobs.
