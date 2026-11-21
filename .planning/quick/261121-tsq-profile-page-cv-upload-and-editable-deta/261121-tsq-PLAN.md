---
phase: quick-261121-tsq
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - ui/src/api.ts
  - ui/src/pages/Profile.tsx
  - ui/src/App.tsx
  - ui/src/index.css
  - ui/src/lib/profileForm.ts
  - ui/src/lib/profileForm.test.ts
  - ui/src/lib/settingsForm.ts
  - api/test_ui_smoke.py
autonomous: true
requirements: [UI-04, PROF-01]

estimate:
  tokens: 60000
  raw_tokens: 60000
  tasks: 2
  confidence: low

must_haves:
  truths:
    - "The nav link Profile opens /profile, which shows the Profile page (h1 Profile, tab title 'Profile · Job Helper'), not the 'This page is not built yet' placeholder; a direct load of /profile works because Flask's ui() fallback serves index.html"
    - "With no CV stored the page says 'No CV uploaded'; after a PDF or DOCX upload through the file input labelled 'Upload your CV' it says 'Saved CV: cv.docx' (or cv.pdf), the name the server reports, never the client's file name"
    - "A rejected upload (wrong type, unreadable, too big) shows the server's message, e.g. 'Upload a PDF or DOCX file', in a role=alert paragraph and changes nothing"
    - "After an upload the Full name, Email, Phone, LinkedIn URL and Skills fields show the profile the server returned"
    - "Editing the details and clicking Save details sends PUT /api/profile with exactly name, email, phone, linkedin, skills (never cv_file, which the server rejects with 400) and shows 'Profile saved. New jobs have been re-scored.' or the error in role=alert"
    - "Typed details are never lost: the file input is disabled while there are unsaved edits, and a re-upload after saving keeps what the person typed (the server's merge_profile fills only empty fields)"
    - "The page has the help text 'Autofill uses these to fill application forms. Upload your CV to fill them in, then check and correct them.' and the Full name hint says autofill splits it at the first space into first and last name"
    - "At 320 px wide, light and dark, the page has no horizontal scroll and the buttons are at least 44 px tall"
    - "All gates pass: npm test (89 at HEAD, at least 92 after), lint exit 0 with no new warnings, build, test_ui_smoke (32 at HEAD, 33 after), test_api (64, unchanged); nothing staged or committed; the user's server on 8765 and api/data untouched"
  artifacts:
    - path: "ui/src/pages/Profile.tsx"
      provides: "Profile page: CV upload section and details form"
    - path: "ui/src/lib/profileForm.ts"
      provides: "Details type and detailsFrom(profile) that drops cv_file"
    - path: "ui/src/lib/profileForm.test.ts"
      provides: "node --test cases for detailsFrom and isDirty on Details"
    - path: "ui/src/api.ts"
      provides: "Profile type; request() passes a FormData body through as multipart"
    - path: "api/test_ui_smoke.py"
      provides: "test_profile_page"
  key_links:
    - from: "ui/src/App.tsx"
      to: "ui/src/pages/Profile.tsx"
      via: "path === '/profile' renders the page; '/profile' removed from the placeholder list"
      pattern: "path === '/profile'"
    - from: "ui/src/pages/Profile.tsx"
      to: "POST /api/profile/cv"
      via: "request('POST', '/api/profile/cv', FormData with field cv)"
      pattern: "/api/profile/cv"
    - from: "ui/src/api.ts request()"
      to: "fetch"
      via: "FormData body sent as-is with no Content-Type header, so the browser adds the multipart boundary"
      pattern: "instanceof FormData"
    - from: "ui/src/pages/Profile.tsx save"
      to: "PUT /api/profile"
      via: "payload is detailsFrom(...) so cv_file is never sent"
      pattern: "detailsFrom"
---

<objective>
Add the Profile page to the React UI: upload a CV and see and correct the details autofill uses (full name, email, phone, LinkedIn URL, skills). The backend has existed since Phase 3, but /profile still shows a placeholder, so the profile stays empty. Autofill then cannot fill first name, last name or email.

Purpose: the person can fill their profile once from their CV, fix what the CV reader got wrong, and autofill fills the basic fields on every application.

Output: ui/src/pages/Profile.tsx, ui/src/lib/profileForm.ts and its test, small edits to api.ts, App.tsx, settingsForm.ts and index.css, and one new browser smoke test.

Planner decisions (each is reversible, a few lines):
- No backend change. `core.merge_profile` fills only empty name, email, phone and LinkedIn fields and appends new skills after the existing ones. `test_cv_upload_keeps_hand_edits` in api/test_api.py already covers this. A re-upload never overwrites what the person typed and saved. Known edge: a skill the person removed, or a field they cleared, comes back on re-upload if the CV has it. The CV hint text says what an upload does, so this is not a surprise.
- Skills use the existing TagInput component (the Settings career-fields pattern: Enter or comma adds, each tag has a 44 px Remove button). This is used instead of a comma or one-per-line text box, so no list-parsing helper is needed.
- The CV upload starts as soon as a file is picked (no separate Upload button). The input is disabled while the details form has unsaved edits, with the hint "Save your details first, then upload." The upload response replaces the form, so this stops typed text from being lost.
- The client rejects a file over 10 MB before sending it, with the server's own text "CV is larger than 10 MB". If the client sent it, the server would answer after reading only the first 10 MB, and the browser could see a reset connection. The person would then get the misleading "Is the app still running?" message.
- The details form has `noValidate`. The server accepts any text, and a native type=url check would block a pasted "linkedin.com/in/me". The email, tel and url input types stay because they bring up the right phone keyboard and autocomplete.
- Out of scope for this quick task: the other PLAN.md Profile-page parts (common questions, cover letter template, saved answers list). They are a later UI slice.

Rules for the executor:
- Do NOT stage or commit anything. The user approves every commit.
- The user's Job Helper server is running on port 8765 using api/data. Do not stop or restart it. Do not touch api/data. Do not upload anything to it or call its API. Never run `api/test_ui_smoke.py --serve`, because it binds 8765. The smoke test uses port 0 and its own temp DB (JOBHELPER_DB), so its CV files go to a temp dir.
- No new dependencies (npm or pip). The code must run on Python 3.9 and 3.12.
</objective>

<execution_context>
@~/.claude/gsd-core/workflows/execute-plan.md
@~/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.claude/CLAUDE.md

Read before editing:
@ui/src/App.tsx
@ui/src/api.ts
@ui/src/pages/Settings.tsx
@ui/src/lib/settingsForm.ts
@ui/src/lib/settingsForm.test.ts
@ui/src/lib/errors.ts
@ui/src/components/Field.tsx
@ui/src/components/TagInput.tsx
@ui/src/index.css

Backend facts (already read by the planner; no changes needed):
- api/app.py `_profile_json` returns {name, email, phone, linkedin, skills, cv_file}. cv_file is "cv.pdf", "cv.docx" or "".
- `GET /api/profile` returns that shape. `PUT /api/profile` takes a partial JSON object of the 5 profile keys. An unknown key (including cv_file) gives 400 {"error": "Unknown profile field: cv_file"}. A wrong type gives 400. On success it returns the full shape and re-scores new jobs.
- `POST /api/profile/cv` takes the multipart field `cv`. It returns 400 "No file uploaded", "Upload a PDF or DOCX file", "CV is larger than 10 MB" or the reader's message. On success it stores the file under a fixed name, merges the profile, re-scores new jobs and returns the full shape.
- api/autofill.py `_profile_value`: the first word of name is the first name, the remaining words are the last name.
- api/test_ui_smoke.py: tests run in definition order and each one starts with `fresh()`. Helpers: `new_page(browser, width, scheme)`, `nav_link(page, name)`, `no_hscroll(page)`, `seed_settings`. Run one test with `.venv/bin/python api/test_ui_smoke.py test_name`. It needs a fresh `npm --prefix ui run build`.
</context>

<tasks>

<task type="tracer">
  <name>Task 1: End-to-end CV upload on /profile (route, multipart request, CV section, smoke test)</name>
  <files>ui/src/api.ts, ui/src/pages/Profile.tsx, ui/src/App.tsx, ui/src/index.css, api/test_ui_smoke.py</files>
  <action>
ui/src/api.ts:
- Add `export type Profile = { name: string; email: string; phone: string; linkedin: string; skills: string[]; cv_file: string }`.
- In `request()`, compute a local `json` flag: body is not undefined and is not `instanceof FormData`. Send the Content-Type application/json header and JSON.stringify only when `json` is true. Otherwise pass the body through as-is (a FormData, or undefined) with no headers, so the browser sets multipart/form-data with its boundary. Add a one-line comment saying why. JSON callers keep the same behaviour, and error handling (NetworkError, errorText) is unchanged.

ui/src/pages/Profile.tsx (new; default export `ProfilePage({ onSaved }: { onSaved: () => void })`, modelled on Settings.tsx):
- Wrapper `div.page-narrow`. Always render `<h1 tabIndex={-1}>Profile</h1>` first, because App focuses `main h1` on navigation. Under it, one `<p>` with exactly: "Autofill uses these to fill application forms. Upload your CV to fill them in, then check and correct them."
- Load `GET /api/profile` in an effect with an AbortController and a retry counter. Copy Settings: set state inside `.then`, never synchronously in the effect body. While loading show `<p role="status">Loading your profile…</p>`. On failure show a `div.panel` with "Could not load your profile. Is the app still running?" and a "Try again" btn-secondary.
- Keep `cvFile` (string) in state. In this task, also keep the loaded profile in state so later fields can show it. Task 2 adds the form state.
- Once loaded, render `<section>` with `<h2>Your CV</h2>` and a `<p>` showing `Saved CV: ${cvFile}` as one text string when cvFile is set, otherwise exactly "No CV uploaded".
- Below that, a `div.field`: a `<label htmlFor="cv-file">` "Upload your CV", a `p.hint` with id `cv-file-hint` and the text "PDF or Word (.docx), up to 10 MB. It fills in empty details and adds new skills; anything you have typed is kept.", and an `<input id="cv-file" type="file" accept=".pdf,.docx" aria-describedby="cv-file-hint">`.
- Its onChange reads `e.target.files?.[0]`, then sets `e.target.value = ''` so the same file can be picked again, then calls `upload(file)` when there is one.
- `upload(file)`: if `file.size > 10 * 1024 * 1024`, show the error "CV is larger than 10 MB" and return. Add a comment that this mirrors app.py MAX_CV_BYTES and stops the server reset on oversize bodies. Otherwise set uploading true, clear the previous upload message, build a FormData with `append('cv', file)` and await `request<Profile>('POST', '/api/profile/cv', fd)`.
- On success: set cvFile from the response, store the returned profile, show "CV uploaded. Check your details below." and call `onSaved()`. The upload re-scores new jobs, the same as Settings' refresh.
- On failure: show `messageFor(e, 'Could not upload your CV. Is the app still running? Try again.')`, so a server 400 shows its own message.
- Always set uploading false at the end. While uploading, show `<p role="status">Reading your CV…</p>` and disable the input.
- The message paragraph uses the Settings pattern: `role={ok ? 'status' : 'alert'}` with class msg-ok or msg-bad. All text is rendered as React text. Do not use dangerouslySetInnerHTML.

ui/src/App.tsx: import ProfilePage from './pages/Profile.tsx'. Render `{path === '/profile' && <ProfilePage onSaved={jobs.refresh} />}` next to the Settings line. Remove '/profile' from the placeholder `includes` list so only '/queue' and '/dashboard' stay placeholders. PAGES already has '/profile': 'Profile', so the nav link exists.

ui/src/index.css: add `input[type="tel"]` and `input[type="url"]` to the existing text, email and password input selector (Task 2 uses them). Add one rule for `input[type="file"]` with max-width 100%, min-height 44px and font inherit, so it fits at 320 px and meets the touch size.

api/test_ui_smoke.py:
- Add `import io` to the stdlib imports and `import docx  # noqa: E402` next to the playwright import (python-docx is already in the venv; test_api.py uses it).
- Add helpers `cv_docx(*lines)` (a docx.Document with one paragraph per line, saved to a BytesIO, returns the bytes) and `saved_profile()` (db.connect, db.get_profile, close; the same shape as saved_settings).
- Add a module constant DOCX_MIME for the .docx MIME type.
- Add `test_profile_page(browser)` after `test_sources_layout` and before `def card(`. It does the following:
  - goto BASE + "/profile". Expect the h1 "Profile", the title "Profile · Job Helper", nav_link Profile with aria-current page, and count 0 for the text "This page is not built yet. It will arrive in a later update.".
  - Expect "No CV uploaded" to be visible.
  - Get `cv = page.get_by_label("Upload your CV", exact=True)`. Call set_input_files with a payload dict {name "notes.txt", mimeType "text/plain", buffer b"hello"}. Expect get_by_role("alert") to have the text "Upload a PDF or DOCX file", and "No CV uploaded" to still be visible.
  - Then set_input_files with {name "me.docx", mimeType DOCX_MIME, buffer cv_docx("Jane Doe", "jane@example.com | 07700 900123", "Skills", "Excel, SQL")}. Expect "Saved CV: cv.docx" and "CV uploaded. Check your details below." to be visible. Assert saved_profile()["name"] == "Jane Doe" and ["email"] == "jane@example.com".
  </action>
  <verify>
    <automated>npm --prefix ui run build && .venv/bin/python api/test_ui_smoke.py test_profile_page test_shell_navigation test_shell_layout_320</automated>
  </verify>
  <done>The build succeeds. The smoke run prints "ok: 3 tests". /profile is a real page. A bad file shows the server's 400 message in role=alert. A DOCX upload stores cv.docx and fills the profile, and the page says "Saved CV: cv.docx".</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Editable details form (Full name, Email, Phone, LinkedIn URL, Skills) with save, dirty guard and 320 px check</name>
  <files>ui/src/lib/profileForm.ts, ui/src/lib/profileForm.test.ts, ui/src/lib/settingsForm.ts, ui/src/pages/Profile.tsx, api/test_ui_smoke.py</files>
  <behavior>
    - detailsFrom(profile) returns exactly the keys email, linkedin, name, phone, skills (sorted check) with the values carried over; cv_file is absent, so JSON.stringify of the result never contains "cv_file"
    - isDirty(detailsFrom(p), detailsFrom(p)) is false
    - isDirty is true after a name change and true after a skill is appended
  </behavior>
  <action>
RED first. Create ui/src/lib/profileForm.test.ts in the style of settingsForm.test.ts (node:test, node:assert/strict, `import type { Profile } from '../api.ts'`, a `server` Profile fixture with cv_file 'cv.pdf') with the three behaviours above. Import `isDirty` from './settingsForm.ts' and `detailsFrom` from './profileForm.ts'. Run `npm --prefix ui test` and check that it fails.

GREEN:
- ui/src/lib/profileForm.ts: export `type Details = Omit<Profile, 'cv_file'>` and `detailsFrom(p: Profile): Details`, which builds the object from the five fields by name, not with a rest spread. Add a one-line comment: PUT /api/profile rejects unknown fields, so cv_file must never be sent back.
- ui/src/lib/settingsForm.ts: change only the signature of `isDirty` to the generic `isDirty<T>(f: T, saved: T): boolean`. The body stays the same, and Settings and its tests keep working.

ui/src/pages/Profile.tsx, building on Task 1:
- Replace the stored profile with Settings-style `saved` and `form` state, both of type `Details | null`, filled from `detailsFrom(response)` on load, on upload success and on save success. Keep cvFile separate.
- `edit(patch)` merges into form and clears the save result, as in Settings.
- `dirty = form && saved && isDirty(form, saved)`.
- The CV file input is also disabled while `dirty`. When dirty, render a `p.hint` with id `cv-file-dirty` and the text "Save your details first, then upload.", and add that id to the input's aria-describedby only while it is shown.
- Below the CV section, render `<form noValidate onSubmit={preventDefault then save}>` with `<section><h2>Your details</h2>` holding the existing Field component five times plus TagInput:
  - Field id profile-name, label "Full name", autoComplete "name", hint exactly "Autofill splits this at the first space: the first word is your first name, the rest is your last name."
  - Field id profile-email, label "Email", type "email", autoComplete "email".
  - Field id profile-phone, label "Phone", type "tel", autoComplete "tel".
  - Field id profile-linkedin, label "LinkedIn URL", type "url", autoComplete "url", hint "Your LinkedIn profile address, for forms that ask for it."
  - TagInput id profile-skills, label "Skills", hint "Used to rank jobs and in your cover letter. Press Enter to add each one.", placeholder "e.g. Excel", addLabel "Add skill", tags form.skills, onChange edits skills.
- After the section, a submit button "Save details" with class btn btn-accent, disabled when `saving || uploading || !dirty`. After it, the Settings-style result paragraph.
- `save()` sends `request<Profile>('PUT', '/api/profile', form)`. form is already a Details, so it has no cv_file. On success: set saved and form from detailsFrom(response) and cvFile from the response, show "Profile saved. New jobs have been re-scored." and call `onSaved()`. On failure: show `messageFor(e, 'Could not save your profile. Is the app still running? Try again.')` in role=alert.
- The save button and message live inside the form, after the section, exactly as in Settings.

api/test_ui_smoke.py: extend test_profile_page after the Task 1 upload steps.
- `name = page.get_by_label("Full name", exact=True)`. Expect the value "Jane Doe", Email to have the value "jane@example.com", and the button "Remove Excel" to be visible.
- `name.fill("Janet Doe")`, then expect cv to be disabled.
- Fill "LinkedIn URL" with "linkedin.com/in/janet". This has no scheme, which proves noValidate lets it save.
- Click "Save details". Expect "Profile saved. New jobs have been re-scored." to be visible.
- Assert saved_profile() has name "Janet Doe", linkedin "linkedin.com/in/janet" and skills ["Excel", "SQL"]. Expect cv to be enabled.
- Wrap a re-upload of the same docx in `with page.expect_response("**/api/profile/cv"):`. Then expect name to still have the value "Janet Doe" (the upload keeps typed details).
- page.reload(). Expect name "Janet Doe" and "Saved CV: cv.docx" to be visible.
- For scheme in ("light", "dark"): open new_page(browser, 320, scheme), goto /profile, expect the h1 "Profile" and the Full name field to be visible, call no_hscroll, and assert the "Save details" and "Add skill" buttons' bounding_box heights are >= 44.
  </action>
  <verify>
    <automated>npm --prefix ui test && npm --prefix ui run lint && npm --prefix ui run build && .venv/bin/python api/test_ui_smoke.py test_profile_page test_settings_save test_settings_validation_and_reed_key</automated>
  </verify>
  <done>npm test passes with at least 92 tests (89 at HEAD). oxlint exits 0 with no warning beyond the existing App.tsx:33 set-state-in-effect one. The build succeeds. The smoke run prints "ok: 3 tests". The details save through PUT without cv_file. Upload is disabled while edits are unsaved, and a re-upload keeps typed values. The page fits at 320 px.</done>
</task>

</tasks>

<threat_model>
Threat IDs continue the quick-task series (T-psv, T-qy7, T-slu); this plan uses T-tsq.

## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| browser to local Flask | The page sends a CV file and profile JSON to /api/profile and /api/profile/cv; the existing `local_only` before_request rejects non-localhost hosts and cross-site Origins |
| CV contents to page | Text extracted from an uploaded CV (name, email, skills) comes back from the server and is shown in inputs and tags |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-tsq-01 | Tampering | Profile.tsx rendering of CV-extracted text | medium | mitigate | Values are shown only as React text and input values (escaped). No dangerouslySetInnerHTML. The CV name shown is the server's fixed cv.pdf or cv.docx, never the client's file name. |
| T-tsq-02 | Denial of service | oversized CV upload | low | mitigate | The client rejects files over 10 MB before sending. The server keeps its MAX_CV_BYTES read cap and its 400. |
| T-tsq-03 | Tampering | lost profile data (typed details replaced by an upload response) | medium | mitigate | The file input is disabled while the form has unsaved edits. Server merge_profile only fills empty fields, which test_cv_upload_keeps_hand_edits and the new smoke re-upload step both assert. |
| T-tsq-04 | Tampering | request() FormData branch | low | mitigate | Only a FormData body skips JSON. No Content-Type is set by hand, so the browser writes the multipart boundary. The existing JSON callers are covered by the full smoke suite. |
| T-tsq-05 | Information disclosure | personal details (name, email, phone) | low | accept | Stored only in the local SQLite profile row as before. No new route, no logging of values, and the API is still local-only. |
| T-tsq-SC | Tampering | npm/pip/cargo installs | high | accept | No package installs. It uses React, existing components and python-docx, which is already in the venv. |
</threat_model>

<verification>
Run from the repo root. Baselines were measured at HEAD by the planner: npm test 89 passed; test_ui_smoke 32 tests (test_shell_navigation passes); test_api "ok: 64 tests"; oxlint exits 0 with one warning (App.tsx:33).
- `npm --prefix ui test`: at least 92 passed, 0 failed.
- `npm --prefix ui run lint`: exit 0, no new warnings.
- `npm --prefix ui run build`: succeeds. It writes the gitignored api/static.
- `.venv/bin/python api/test_ui_smoke.py`: "ok: 33 tests" (the full suite, so the request() change is checked against every existing page).
- `.venv/bin/python api/test_api.py`: "ok: 64 tests" (no backend change).
- `git diff --cached --quiet` succeeds (nothing staged). Nothing is committed. Port 8765 and api/data were not touched.
</verification>

<success_criteria>
- /profile is a real page reached from the nav. It shows the stored CV name or "No CV uploaded".
- A PDF or DOCX upload fills the details from the response. A rejected upload shows the server's message in role=alert.
- Full name, Email, Phone, LinkedIn URL and Skills can be edited and saved through PUT /api/profile, with saved and error states like Settings.
- The help text and the first/last-name split hint are present. Labels are accessible. The page works at 320 px.
- No new dependency and no backend change. All five gates pass. Nothing is staged or committed.
</success_criteria>

<output>
Create `.planning/quick/261121-tsq-profile-page-cv-upload-and-editable-deta/261121-tsq-SUMMARY.md` when done. Include:
- the baselines (89 / 32 / 64) and the final gate outputs
- the planner decisions as built: no backend change (merge_profile fills only empty fields; a removed skill or cleared field comes back on re-upload), TagInput for skills, upload on file pick with the unsaved-edits guard, the client 10 MB check, noValidate
- a note for the user: Flask serves api/static from disk, so the rebuilt UI shows on the running app's next page load with no restart. The API is unchanged.
- the statement that nothing was staged or committed
</output>
