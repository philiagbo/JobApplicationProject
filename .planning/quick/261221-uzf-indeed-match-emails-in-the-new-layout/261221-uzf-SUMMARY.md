---
quick_id: 261221-uzf
slug: indeed-match-emails-in-the-new-layout
date: 2026-12-21
status: complete
---

# Indeed match emails in the new layout

Asked for by the owner on 2026-12-21: job 483 was titled "This is a bad match", and its link was Indeed's "not interested" feedback link.

- **Cause.** Indeed changed its "job match" email by 2026-12-20. The title link is now followed by one "Company · Location" line, then
  View job and a "This is a bad match" feedback link, then a "Job details" list of chips. The reader took the nearest link above the first
  label as the job, which became the feedback link. The 2026-12-20 email (Junior AI Developer) gave no job at all.
- **Fix** (`alerts.parse_indeed_match`). The email's heading "Title @ Company" names the title link. Without a heading, the nearest link
  is used but never View job, Learn more or a good/bad match link. A single info line is split on " · ". Job details and Benefits are
  labels; salary, job type and work mode are read from the Job details chips too. The introduction stops before the job card. The old
  layout still gives the same result (`test_parse_indeed_match_sample`).
- **Data.** Nothing in the database was changed. The Gmail lookback starts on 2026-12-20, so the first check after a restart reads both
  emails again and stores the two real jobs. Job 483 stays in the Apply queue until the person clicks Skip job; opening it again sends
  Indeed "not interested" feedback.

Test: `test_parse_indeed_match_new_layout` (test_gmail), on a made-up email in the new layout. The real emails were read once to find the
layout and are not in the repo: they carry the person's name, tracking links and Indeed profile details.
