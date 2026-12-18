---
phase: quick-261218-hxn
plan: 01
subsystem: dashboard
requirements: [UI-03]
status: complete
commits: 1
---

# Quick 261218-hxn: Dashboard next-step tiles and score by website

- `GET /api/stats` gains `waiting` and `found_scores`; the existing fields are unchanged.
- "Waiting for you": Strong matches (new jobs scoring 90 or more, `db.STRONG_SCORE`) links to Jobs, which already lists best first. In your Apply queue shows the count and the oldest job's age, and links to the queue.
- "By job website" has a Score column: the average for jobs found this week, or a dash when none were found.
- At 320px the table columns are tighter, so site names and headings never split mid-word.

## Tests

- test_api 77, test_setup 15 (ui build: fresh), test_ui_smoke 56, ui lib 128: all pass. Lint: only the two old App.tsx warnings.
- One earlier full browser run failed in a swipe-card toast check; the three full runs after it passed.

Commit: 383dad0
