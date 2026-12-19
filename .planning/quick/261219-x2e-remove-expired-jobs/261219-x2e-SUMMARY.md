---
status: complete
commits: [1576b98]
---

# Quick task 261219-x2e: remove expired jobs

**Change**
- `jobs.expires_at` and `jobs.expiry_checked_at`. Reed's search fills the date for new jobs; `sources.closing` asks the Reed API, or reads
  the job's own page on other sites (404, 410 or a past `validThrough`).
- The details thread runs `watcher._expiry_step` when no description is waiting: one job a second, each again after 3 days, and a
  10 minute pause after a failed answer. A failed or odd answer never removes a job.
- A closed job becomes `expired`: hidden from Jobs and from Waiting, never deleted, and new again if its source lists it again.
  A job with an open tab is left alone.
- LinkedIn and Indeed are never fetched, so a job from them leaves the Jobs page 30 days after it was found. Queued ones stay.
- The Apply queue names the queued jobs it removed in the last 7 days (`GET /api/queue/expired`).

**Tests:** all eight Python suites pass, with four new expiry tests and one page test.

**Known limits:** the 30 days is a guess. A site that answers "this job has closed" as a normal page without a date is missed.
Reed jobs are only checked while a Reed key is saved.
