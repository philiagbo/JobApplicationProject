---
quick_id: 261217-hgf
mode: quick
---

# Saved answers section on Profile

Saved answers get their own section on the Profile page, so the person can edit, add and delete them. Setup step 8 links there instead of the Apply queue's Questions box. This reverses the Phase 7 D-26 "manager page out of scope" note, at the user's request (placement: Profile section; actions: edit, add, delete).

The API is unchanged: GET/POST /api/answers, PUT/DELETE /api/answers/<id> already exist (PROF-02).

## Tasks

1. `ui/src/components/SavedAnswers.tsx`: list every answer (question shown with a capital first letter), a text box per answer with its own Save and Delete, and an Add form (question + answer) at the end. Per-row errors come from the API (for example the answer-block rules). Rendered on `ui/src/pages/Profile.tsx` after Cover letter, with `h2#saved-answers` so `useHashTarget` lands on it.
2. Setup: `ui/src/lib/setup.ts` links `answers` to `/profile#saved-answers`; `ui/src/lib/setupSteps.ts` help says Go to Profile. Update `ui/src/lib/setup.test.ts`.
3. `api/test_ui_smoke.py::test_saved_answers`: edit, add and delete through the page, plus the Setup Go to link. Rebuild `api/static`.

## Verify

`npm --prefix ui test`, `npm --prefix ui run lint`, `npm --prefix ui run build`, then each `api/test_*.py` file as a script.
