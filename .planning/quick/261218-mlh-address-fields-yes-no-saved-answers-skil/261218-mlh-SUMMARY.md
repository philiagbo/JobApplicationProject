---
phase: quick-261218-mlh
plan: 01
status: complete
requirements: [UI-04, PROF-02, PROF-03]
commits: 0
---

# Quick 261218-mlh: Address fields, Yes/No saved answers, Skills under the CV

Nothing was committed or staged (user approves every commit). STATE.md and ROADMAP.md untouched.

## What changed

- `api/core.py`: `ANSWER_ALIASES` / `canonical_question` (form wording to stored question); `find_answer` canonicalises the label, only fuzzy-matches rows with the same numeric tokens (filtered before choosing), and joins the address parts for full-address labels.
- `api/db.py`: seeds are now Address line 1, Address line 2, City or town, Postcode (16 to 19 seeds); `seed_answers` folds old alias rows into the parts and drops a blank "what is your address"; `_row` adds computed `yes_no` to list/save/update; `save_answer` and `update_answer` canonicalise and clear `unanswered` under both the typed and canonical question.
- `api/test_core.py`, `api/test_api.py`, `api/test_setup.py`: new tests written first (failed before), counts 16 to 19.
- `ui/src/pages/Profile.tsx`: Skills TagInput moved under "Upload your CV"; one form wraps "Your CV" and "Your details", one "Save details" button.
- `ui/src/components/SavedAnswers.tsx`: address group (fieldset, 4 inputs, autocomplete, one Save, changed fields only, per-field failure keeps draft); Yes / No / "Ask me on the form" radios for `yes_no` rows, with the "Your saved answer: ..." note for other text.
- `ui/src/index.css`: width rule narrowed to `input[type="text"]` so radios are not stretched.
- `api/test_ui_smoke.py`: extended `test_profile_page` and `test_saved_answers`, new `test_saved_answers_address_and_yes_no`.
- `api/static`: rebuilt (old hashed assets deleted, new ones untracked).

## Test results

- test_core.py: ok, 86 tests
- test_api.py: ok, 81 tests
- test_setup.py: ok, 15 tests (ui build: fresh)
- test_autofill.py: ok, 74 tests, live browser ok
- test_ui_smoke.py (full): ok, 57 tests
- npm test: 128 pass, 0 fail
- npm run lint: 0 errors, 2 warnings in App.tsx (pre-existing, not touched)
- Screenshots of /profile at 1280 and 320 wide from a temp DB: layout correct, no horizontal scroll.

## Deviations

- The plan's full-address aliases are stored in the same alias table and map to the legacy "what is your address" question, so no separate join branch for labels is needed; a filled legacy row wins naturally.
- `update_answer` only canonicalises when the request changes `question`; otherwise editing a kept old alias row (for example a conflicting "zip") would try to rename it onto the canonical row and fail with 409.
- An existing smoke assertion that expected a text box for the learned "Do you hold a security clearance?" answer "No" was changed to expect Yes/No radios (correct under the new rule).

## Not verified

- Real user database never opened; migration tested only on temp DBs with simulated legacy rows.
- Windows not tested.
