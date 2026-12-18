---
status: testing
phase: 08-dashboard
source: [08-VERIFICATION.md]
started: 2026-12-17T00:00:00Z
updated: 2026-12-17T22:30:00Z
---

## Current Test

number: 1
name: Dashboard look and keyboard use at 1280px and 320px, light and dark
expected: |
  Run `.venv/bin/python api/test_ui_smoke.py --serve` and open /dashboard. Tiles lay out cleanly, delta lines show arrow + word,
  progress bars look right and the focus ring is visible.
awaiting: user response

## Tests

### 1. Dashboard look and keyboard use at 1280px and 320px, light and dark
expected: Tiles, delta arrows, progress bars and focus ring look right at both widths in both themes.
result: [pending]

### 2. WR-02 edge: one extra backfill on an old database whose log was already emptied
expected: You accept that such a database is backfilled once more on its first start after the fix, then never again.
result: [pending]

## Summary

total: 2
passed: 0
issues: 0
pending: 2
skipped: 0
blocked: 0

## Gaps
