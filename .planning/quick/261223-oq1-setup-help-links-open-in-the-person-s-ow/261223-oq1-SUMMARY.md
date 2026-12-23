---
phase: quick-261223-oq1
plan: 01
subsystem: setup-help-links
tags: [flask, react, google-signin]
status: complete
commits: 0
plan_head_before: 6a9ee553e8398bd7af383256ee33cef6a16b2036
plan_head_after: 6a9ee553e8398bd7af383256ee33cef6a16b2036
actuals:
  tasks: 2
  commits: 0
key-files:
  modified:
    - api/app.py
    - api/test_api.py
    - ui/src/components/SetupStep.tsx
    - ui/src/components/GmailConnect.tsx
    - ui/src/pages/Settings.tsx
    - api/static/index.html
  created:
    - api/static/assets/index-Da_1Vv54.js
  deleted:
    - api/static/assets/index-CXONBoXP.js
---

# Quick 261223-oq1: Setup and Settings help links open in the person's own browser

Help links POST to the new `/api/open-own`, which hands the URL to `browser.open_own`, so Google sign-in pages open in the everyday browser and not the job window.

## What changed
- `api/app.py`: `POST /api/open-own`. It accepts only URLs that pass `core.http_url`, and replies 400 JSON otherwise. The existing local-only guard returns 403 for a foreign Origin.
- `api/test_api.py`: `test_open_own_opens_a_help_link_in_the_persons_browser` covers the allowed URL, `javascript:`, `file:`, a non-string, a missing url, a non-JSON body and a foreign Origin. It failed before the route existed.
- `SetupStep.tsx` `Ext`: the anchor is unchanged (href, target, rel). Its onClick posts to the route and falls back to `window.open` on any failure. The hidden suffix now reads "(opens in your own browser)".
- `GmailConnect.tsx` ("How to make one") and `Settings.tsx` ("Get a free key") now use `Ext`.
- `api/static` rebuilt: old hashed bundle deleted, new one added, index.html updated.
- JobCard, QueueRow and SourceLabel are untouched.

## Deviations from Plan
None. The plan was executed as written. Nothing was staged or committed, per the standing rule.

## Not covered
A real click in a real browser (the final human check). api/test_ui_smoke.py was not run, because it needs Playwright.

## Self-Check: PASSED
Gates: test_api (114 tests), test_setup (15), test_autofill (105), ui tests (141) and the build all pass. Lint has 2 pre-existing warnings in App.tsx, which this change does not touch.
