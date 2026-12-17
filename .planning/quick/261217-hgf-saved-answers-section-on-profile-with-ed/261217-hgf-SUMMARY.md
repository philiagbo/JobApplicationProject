---
quick_id: 261217-hgf
status: complete
---

# Saved answers section on Profile: summary

The Profile page has a Saved answers section after Cover letter. Each saved answer has its own text box, Save and Delete. An Add a question form adds a new question and answer. Adding a question that already exists updates it (POST /api/answers returns 200), so it never makes a duplicate. Setup step 8 now says Go to Profile and lands focused on `#saved-answers`. Before, it sent people to the Apply queue's Questions box. This reverses the Phase 7 D-26 note at the user's request.

## Files

- `ui/src/components/SavedAnswers.tsx` (new): list, per-row save and delete with confirm, add form, load error with Try again
- `ui/src/pages/Profile.tsx`: renders the section
- `ui/src/lib/setup.ts`, `ui/src/lib/setupSteps.ts`, `ui/src/lib/setup.test.ts`: step 8 link and help
- `ui/src/index.css`: row actions and spacing
- `api/test_ui_smoke.py`: `test_saved_answers` covers the Setup link, edit, add and delete
- `api/static/`: rebuilt

No API change.

## Verified

- `npm --prefix ui test`: 121 pass
- `npm --prefix ui run lint`: clean
- Every `api/test_*.py` run as a script passes, including 51 smoke tests
- Screenshots at 1280px and 320px show no horizontal overflow

## Known limits

- A deleted starter question (one of the 16 seeded by `db.seed_answers`) comes back, empty, the next time the app starts. Empty answers are never used to fill forms, so it only reappears in the list.
- Questions are stored lowercased with no question mark, so the list shows them with a capital first letter only (as the Questions box already does).
