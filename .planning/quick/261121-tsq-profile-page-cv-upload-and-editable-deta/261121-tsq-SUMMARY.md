---
phase: quick-261121-tsq
plan: 01
subsystem: ui
tags: [profile, cv-upload, react]
requirements: [UI-04, PROF-01]
status: complete
commits: 0
actuals:
  tasks: 2
---

# Quick 261121-tsq: Profile page with CV upload and editable details

/profile is now a real page: upload a PDF or DOCX CV, then check and correct full name, email, phone, LinkedIn URL and skills, saved through PUT /api/profile.

## Gates

Baselines at HEAD: npm test 89, test_ui_smoke 32, test_api 64.

- npm test: `# tests 92`, `# pass 92`, `# fail 0`
- npm run lint: exit 0, one warning (the existing App.tsx set-state-in-effect one, now at line 34 because of the added import)
- npm run build: succeeds
- api/test_ui_smoke.py: `ok: 33 tests`
- api/test_api.py: `ok: 64 tests`

## Files changed (nothing staged or committed)

- ui/src/pages/Profile.tsx (new)
- ui/src/lib/profileForm.ts (new)
- ui/src/lib/profileForm.test.ts (new)
- ui/src/api.ts (Profile type; request() passes FormData through as multipart)
- ui/src/App.tsx (route /profile, removed from placeholder list)
- ui/src/index.css (tel and url inputs share the text input style; file input rule)
- ui/src/lib/settingsForm.ts (isDirty made generic, body unchanged)
- api/test_ui_smoke.py (test_profile_page, cv_docx, saved_profile, DOCX_MIME)

## Decisions as built

- No backend change. merge_profile fills only empty fields, so a skill the person removed or a field they cleared comes back on re-upload if the CV has it.
- Skills use TagInput.
- Upload starts on file pick; the file input is disabled while the form has unsaved edits ("Save your details first, then upload.").
- Client rejects files over 10 MB with "CV is larger than 10 MB" before sending.
- The details form has noValidate so "linkedin.com/in/me" saves.

## Deviations from Plan

None. The plan was executed as written.

## Note for the user

Flask serves api/static from disk, so the rebuilt UI shows on the running app's next page load with no restart. The API is unchanged.

Nothing was staged or committed. Port 8765 and api/data were not touched.
