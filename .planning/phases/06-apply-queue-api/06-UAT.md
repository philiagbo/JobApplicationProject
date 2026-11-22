---
status: testing
phase: 06-apply-queue-api
source: [06-VERIFICATION.md]
started: 2026-11-22T15:06:10Z
updated: 2026-11-22T15:06:10Z
---

## Current Test

number: 1
name: Apply queue page at 320px with long title, reason and question
expected: |
  Everything wraps inside its block, no horizontal scroll, buttons stay 44px,
  the toast does not cover the last row's buttons (64px bottom padding)
awaiting: user response

## Tests

### 1. Apply queue page at 320px wide with a 120-character job title, a 200-character needs-input reason, and a 300-character question label
expected: Everything wraps inside its block, no horizontal scroll, buttons stay 44px, the toast does not cover the last row's buttons (64px bottom padding)
result: [pending]

### 2. Questions box with a 40-option select and a 150-character radio label, driven by keyboard only
expected: Select is usable by keyboard, radio label stays fully clickable, page does not scroll horizontally at 320px
result: [pending]

### 3. On the target Windows PC with Edge: queue a job, click Continue applying, close the tab, skip a job with an open tab, then answer a question while a tab for it is open
expected: Tab opens only on queue or Continue; closing a tab leaves the job Waiting; Skip removes the row and closes the tab; answer text appears in the open form and the job turns Ready; nothing is ever submitted
result: [pending]

### 4. Questions box shows no pre-selected radio or pre-filled text before the person acts
expected: Nothing chosen or typed until the person does it
result: [pending]

## Summary

total: 4
passed: 0
issues: 0
pending: 4
skipped: 0
blocked: 0

## Gaps
