---
phase: quick-261218-hxn
plan: 01
type: execute
requirements: [UI-03]
autonomous: true
---

<objective>
Make the Dashboard point at the next thing to do, using data the app already stores (user-picked, 2026-12-18).
Run inline, without planner or executor subagents.
</objective>

<tasks>
1. `db.stats`: add `waiting` (new jobs scoring 90 or more; Apply queue count and the age of its oldest job) and `found_scores` (average score per source of jobs found this week).
2. Dashboard: a "Waiting for you" section above "This week", hidden when both counts are 0, and a Score column in "By job website".
3. Tests (API, ui lib, browser at 320 and 1280), rebuild api/static.
</tasks>
