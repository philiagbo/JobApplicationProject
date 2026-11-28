---
status: diagnosed
phase: 06-apply-queue-api
source: [06-VERIFICATION.md]
started: 2026-11-22T15:06:10Z
updated: 2026-11-28T12:00:00Z
---

## Current Test

[testing complete]

## Tests

### 1. Apply queue page at 320px wide with a 120-character job title, a 200-character needs-input reason, and a 300-character question label
expected: Everything wraps inside its block, no horizontal scroll, buttons stay 44px, the toast does not cover the last row's buttons (64px bottom padding)
result: pass

### 2. Questions box with a 40-option select and a 150-character radio label, driven by keyboard only
expected: Select is usable by keyboard, radio label stays fully clickable, page does not scroll horizontally at 320px
result: pass

### 3. On the target Windows PC with Edge: queue a job, click Continue applying, close the tab, skip a job with an open tab, then answer a question while a tab for it is open
expected: Tab opens only on queue or Continue; closing a tab leaves the job Waiting; Skip removes the row and closes the tab; answer text appears in the open form and the job turns Ready; nothing is ever submitted
result: pass

### 4. Questions box shows no pre-selected radio or pre-filled text before the person acts
expected: Nothing chosen or typed until the person does it
result: issue
reported: "the autofill or presaved answers aren't available for a website like this: https://career5.successfactors.eu/portalcareer?_s.crb=mJZuCLwUbzjOZ%252fIj7SE7Sj554niOJ7TPCfNHSnEInJI%253d. After I registered my account, no autofill or presaved isn't available"
severity: major

## Summary

total: 4
passed: 3
issues: 1
pending: 0
skipped: 0
blocked: 0

## Gaps

- gap_id: G-06-4
  truth: "Queued SuccessFactors application forms are filled from the CV and saved answers once the person has registered and logged in"
  status: failed
  reason: "User reported: the autofill or presaved answers aren't available for a website like this: https://career5.successfactors.eu/portalcareer?_s.crb=mJZuCLwUbzjOZ%252fIj7SE7Sj554niOJ7TPCfNHSnEInJI%253d. After I registered my account, no autofill or presaved isn't available"
  severity: major
  test: 4
  root_cause: "_adopt only adopts a non-board tab's popup within 30s of the app's own Apply click (apply_at gate); clicked_apply is one-shot and not reset when the slot falls back to the board tab and adopts a fresh employer tab, so a person-clicked Apply popup (the SuccessFactors tab) is never tracked, scanned or filled"
  artifacts:
    - path: "api/autofill.py"
      issue: "_adopt (379-410): line 383 returns when slot.apply_at is None; reset at 400-404 keeps clicked_apply"
    - path: "api/autofill.py"
      issue: "_reap (201-214): falls back to board tab with clicked_apply still True"
    - path: "api/test_autofill.py"
      issue: "no test for a person-opened popup from a non-board tracked tab"
  missing:
    - "Adopt any new tab opened from the slot's current page while it has no form, regardless of who clicked"
    - "Reset clicked_apply when adopting a fresh employer tab from a board tab"
    - "Regression test: board -> employer popup -> app Apply -> tab closes -> person reopens -> person clicks Apply -> form tab filled"
  debug_session: .planning/debug/successfactors-autofill-missing.md
