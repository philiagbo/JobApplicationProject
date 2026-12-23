---
status: testing
phase: 05-autofill-worker
source: [05-VERIFICATION.md]
started: 2026-11-21T12:00:00Z
updated: 2026-11-21T12:00:00Z
---

## Current Test

number: 1
name: End-of-phase demo, steps 1-10 on the Mac with Chrome
expected: |
  Stop the app on port 8765, then run `.venv/bin/python api/test_autofill.py --demo [one real Greenhouse or Lever link]`.
  Two tabs open on their own (Form A, listing). Form A is filled with no outline except a red visa question.
  The bar reads "Needs your input: Do you require visa sponsorship?" and is not clipped. The app clicks Apply once on the listing.
  After you click Submit yourself the job is applied and answers are captured. The board stand-in tab fills nothing,
  and the panel Copy puts text on the clipboard. Closing an unsubmitted tab skips its job (requeued before quick 261222-020);
  Add to queue on another tab's bar puts that job back as Waiting and closes the tab.
  Ctrl+C prints "fixture POSTs: N" where N is your own submit clicks.
awaiting: user response

## Tests

### 1. End-of-phase demo, steps 1-10 on the Mac with Chrome
expected: See Current Test above. The demo prints the full 10-step list.
result: [pending]

### 2. Login persists across an app restart (step 11)
expected: Run `.venv/bin/python api/app.py`, queue a real job, log in to the site in the autofill window, restart the app. The job refills after restart (D-27) and the login persists through the dedicated browser profile, unless the site uses session-only cookies.
result: [pending]

### 3. Silent pause when no browser can start (step 12)
expected: Decide whether this is acceptable. Jobs stay queued, one warning is logged per attempt, start failures retry every minute, and there is no signal in the UI.
result: decided 2026-12-19: not acceptable; the Apply queue now shows a message (quick 261219-k4r)

### 4. Edge on the Windows PC (step 13)
expected: Repeat steps 1-8 with Edge on Windows. Same behaviour: persistent profile, tab-close detection, bar rendering.
result: [pending]

## Summary

total: 4
passed: 1
issues: 0
pending: 3
skipped: 0
blocked: 0

## Gaps
