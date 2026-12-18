---
phase: quick-261218-mlh
plan: 01
type: execute
requirements: [UI-04, PROF-02, PROF-03]
autonomous: true
---

<objective>
Three changes to the Profile page (user-asked, 2026-12-18):
1. The address saved answer becomes four fields: address line 1, address line 2, city or town, postcode.
2. Skills moves from "Your details" into the "Your CV" section, under "Upload your CV".
3. Saved answers that can only be yes or no, starting with "Do you require visa sponsorship?", are Yes/No choices instead of text boxes.

Planned inline by the orchestrator (the user asked for one subagent), executed by one gsd-executor.
</objective>

<constraints>
- NO COMMITS and nothing staged: the user approves every commit. Leave changes in the working tree. Do not edit STATE.md or ROADMAP.md.
- Python 3.9 compatible. No new dependencies. Ponytail style: shortest working diff, reuse existing helpers and CSS.
- Never open, copy or write api/data/jobhelper.db (the user's real data). Tests and manual runs use a temp JOBHELPER_DB.
- Never start the app on port 8765 outside what the existing test harness does. Clean up every browser, server and temp file,
  also when a run fails. Stop only processes you started.
- The app never clicks Submit; do not touch the click rules in api/autofill.py.
</constraints>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Address parts and yes/no flags in the backend</name>
  <files>api/core.py, api/db.py, api/app.py (only if needed), api/test_core.py, api/test_api.py, api/test_autofill.py (only if counts or fixtures need it)</files>
  <action>
  Seeds (db.SEED_QUESTIONS): replace "What is your address?" with "Address line 1", "Address line 2", "City or town", "Postcode", all "".

  Label matching (core.py):
  a. One alias table of normalised labels to the canonical stored question, and one small helper that applies it:
     - address line 1: "address line 1", "address 1", "address line one", "street address line 1"
     - address line 2: "address line 2", "address 2", "address line two", "street address line 2"
     - city or town: "city", "town", "city town", "town city", "town or city", "city or town"
     - postcode: "postcode", "post code", "postal code", "zip", "zip code", "zip postal code", "postal zip code", "zip postcode"
     find_answer canonicalises the form label first, so "City*" or "Zip/Postal code" is an exact hit (ratio 1.0).
     save_answer canonicalises too, so an answer typed in a form updates the Profile field and makes no second row. It must
     still delete the `unanswered` row under BOTH the original and the canonical question. Check update_answer's rename path
     for the same problem.
  b. Bug to fix at the root, in find_answer: "address line 1" and "address line 2" score 0.93, above FUZZY_MIN, so with line 2
     blank a form's "Address line 2" would get line 1's text. A fuzzy hit must have the same set of numeric tokens as the
     label. Apply this while choosing the best row (filter candidates), not after, so a valid weaker candidate is not lost.
  c. A single full-address question ("what is your address", "your address", "full address", "home address", "current address",
     "what is your full address", "what is your home address", "what is your current address") with no non-blank saved row of
     its own gets the non-blank parts joined with ", " in the order line 1, line 2, city or town, postcode. Only when
     address line 1 is non-blank, and never when options are given. Keep the returned dict's shape; use a ratio below 1.0
     (FUZZY_MIN is fine) so autofill marks it amber for checking. A bare "Address" label is deliberately NOT included: on a
     form with separate city and postcode fields it means line 1 only. Say so in a `# ponytail:` comment.

  Existing databases (db.seed_answers or beside it, idempotent, runs every start):
  - Real databases already hold learned rows such as "address line 1", "address line 2", "city" and "zip postal code". After
    seeding, for each alias row whose question is not itself canonical: if the canonical row is blank, move the answer into
    it; then delete the alias row only if its answer is blank or now equals the canonical answer. Otherwise leave it: never
    lose text the person typed. Newest updated_at wins between several alias rows.
  - Delete the old "what is your address" row only when its answer is blank. A filled one stays and keeps matching.

  Yes/no flag: rows returned by list_answers, save_answer and update_answer (so GET, POST and PUT /api/answers) gain
  "yes_no": bool, computed, not stored. One helper in db.py:
  - a seed question: true only for right to work in the UK, visa sponsorship, willing to relocate, full UK driving licence;
    false for every other seed (the equality questions keep their "Prefer not to say" text box)
  - any other saved question: true when its stored answer is exactly yes or no (any case) AND the question starts with do,
    does, did, are, is, have, has, can, will or would
  Do not reject other text for these in the API: forms can teach longer answers such as "Yes, full right to work".

  Tests first. Cover at least: each alias maps; line 2 blank leaves "Address line 2" unmatched while line 1 is filled; the
  joined address (with and without line 2, not with options, not without line 1, own filled row wins); bare "Address" stays
  unmatched; a learned "City" updates the canonical row and clears `unanswered`; migration of learned rows, conflict kept,
  filled old address kept, blank one removed, second init_db changes nothing; yes_no on GET/POST/PUT. Update the existing
  counts (16 becomes 19 seeds; seed[0]) rather than loosening them.
  </action>
  <verify>cd api and run test_core.py, test_api.py, test_setup.py, test_autofill.py with ../.venv/bin/python (see how each file is normally run). test_setup's stale-build check may fail until Task 2 rebuilds the UI. test_core's two `lan.example` tests are known to depend on this machine's DNS.</verify>
  <done>New tests fail before the change and pass after; nothing else regresses.</done>
</task>

<task type="auto">
  <name>Task 2: Profile page: address group, Yes/No choices, Skills under the CV</name>
  <files>ui/src/pages/Profile.tsx, ui/src/components/SavedAnswers.tsx, ui/src/index.css, ui/src/lib/* (with a .test.ts if logic is added), api/test_ui_smoke.py, api/static (build output)</files>
  <action>
  Skills: render the existing TagInput (id profile-skills) in the "Your CV" section, below the upload field and its messages.
  It is still part of the details form data, so wrap both sections in the one <form> with the single "Save details" button
  after "Your details". Keep all ids, the "save first, then upload" rule and focus targets. Make its hint say that
  "Save details" below saves it. Check that Enter in the skills box adds a tag and does not submit the form.

  Address: in Saved answers, show the four address rows as ONE item, first in the list: a <fieldset> with legend
  "Your address", labelled inputs "Address line 1", "Address line 2 (optional)", "City or town", "Postcode", with autocomplete
  address-line1, address-line2, address-level2 and postal-code, and one Save button, enabled when any of the four changed.
  Save sends PUT /api/answers/<id> for changed fields only. If one fails, keep its draft, say so, and keep the ones that
  did save. No Delete button here: clearing a field is enough. If a row is missing (deleted in an older version; seeding
  restores it at the next start), leave out that field and do not crash. Identify the rows by their stored question text.

  Yes/No: a row with yes_no true shows radios Yes, No and "Ask me on the form" (stores ""), using the existing
  .choices/.choice fieldset markup from QuestionsBox.tsx, with the same per-row Save and Delete. Match the stored answer to
  Yes/No ignoring case. If the stored answer is other text, select nothing and show "Your saved answer: <text>. Choose Yes or
  No to replace it." so nothing is changed silently. Every other row keeps its text box.
  The CSS rule `.saved-answers .question input { width: 100% }` must not stretch the radios.

  It must work by keyboard, with 44px targets and no horizontal scroll at 320px. Plain British English.
  Extend test_profile_page and test_saved_answers in api/test_ui_smoke.py for all three changes, including a reload after
  saving. Then run `npm --prefix ui run build` so api/static matches.
  </action>
  <verify>npm --prefix ui test; npm --prefix ui run lint; npm --prefix ui run build; api/test_setup.py; api/test_ui_smoke.py in full. Take a screenshot of /profile at 1280 and 320 wide from a temp database and look at both.</verify>
  <done>All suites pass, the build is fresh, no process is left running, and nothing is staged or committed.</done>
</task>

</tasks>

<output>
Write 261218-mlh-SUMMARY.md in this directory with frontmatter `status: complete` (or incomplete): what changed per file,
the exact test results, any deviation, and anything that could not be checked. Do not commit.
</output>
