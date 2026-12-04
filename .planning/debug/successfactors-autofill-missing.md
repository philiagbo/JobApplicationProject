---
status: diagnosed
trigger: "UAT G-06-4: autofill/presaved answers not available on SuccessFactors career portal after registering an account"
created: 2026-11-28T12:00:00Z
updated: 2026-11-28T12:50:00Z
---

## Current Focus

result: ROOT CAUSE FOUND (goal find_root_cause_only; no code changed)
candidate_causes_checked: code (adoption gate, frame scan, label read, re-scan), environment (tab closed by person or site), data (job URL is a LinkedIn board link, not the SF form)
blind_spot: whether SuccessFactors' portalcareer form fields (resume upload behind a hidden file input, SF custom widgets) are detected once the tab IS tracked; not testable without the live site

bug_class: Bohrbug (deterministic tab-tracking logic; reproducible with local fixtures)
hypothesis: The SuccessFactors tab the person registered in (Chrome tab 1421667485) was never tracked by job 379's slot. _adopt (api/autofill.py:379-410) only adopts a non-board slot's popup inside the 30 s after the app's OWN Apply click (slot.apply_at). The app's one Apply click (clicked_apply) was spent on the first popup chain; that SF tab closed, the slot fell back to the LinkedIn tab, re-adopted the person's second baesystems popup with clicked_apply still True, and the person's own Apply click on it opened the SF tab with apply_at None, so it was ignored.
test: local fixture reproduction (board page -> employer listing popup -> app Apply click opens popup B -> close B -> person re-opens employer popup C -> person clicks Apply on C -> popup D with a form)
expecting: D not in autofill.PAGES, D's fields stay empty, slot.page is C
next_action: run scratchpad repro script against api/test_autofill fixtures

## Symptoms

expected: When a job is queued (or Continue applying is clicked), the Playwright browser thread opens the job's application page and autofills fields from the CV and saved answers; unknown questions go to the Questions box.
actual: "the autofill or presaved answers aren't available for a website like this: https://career5.successfactors.eu/portalcareer?_s.crb=... After I registered my account, no autofill or presaved isn't available"
errors: None reported
reproduction: Test 4 in .planning/phases/06-apply-queue-api/06-UAT.md (queue a SuccessFactors job, register/log in on the portal, observe no fill)
started: Discovered during UAT of phase 6

## Eliminated

- hypothesis: autofill only scans the top frame (no iframe support)
  evidence: _signature and _fill_pass iterate page.frames (autofill.py:341, 556); context.add_init_script injects autofill.js into every frame; /rules fixture already covers an iframe field
  timestamp: 2026-11-28T12:10:00Z
- hypothesis: autofill fills once at open time and never re-scans after navigation/login
  evidence: _step compares a per-frame signature (pathname + field names + password flag) every SIG_SECONDS and re-runs _fill_pass on change; leaving a password page restarts the no-form clock (autofill.py:363-376, 563-565)
  timestamp: 2026-11-28T12:10:00Z

## Evidence

- timestamp: 2026-11-28T12:05:00Z
  checked: api/data/jobhelper.db (read-only)
  found: No job URL on successfactors. The SF tab belongs to job 379 (linkedin source, BAE Systems, https://www.linkedin.com/jobs/view/4492092001), status needs_input, fill_reason "Couldn't find the application form" (REASON_NO_FORM). Every queued job in the DB is a linkedin or reed (board) job.
  implication: the SF form was reached by popups from a board tab, so popup adoption (_adopt) governs which tab is filled. REASON_NO_FORM means the slot was adopted off the board (board False) and its tracked tab never showed a form.
- timestamp: 2026-11-28T12:12:00Z
  checked: copy of automation profile History (visits 449-463)
  found: 00:47:33 LinkedIn job tab; 00:47:39 popup -> jobsearch.baesystems.com listing; 00:47:40 new tab SF careers?career_ns=job_application (from_visit 0 = new tab); 00:47:48 SECOND LinkedIn safety/go -> baesystems listing; 00:48:02 new tab SF careers?career_ns=job_application; 00:48:08 same tab -> SF login/register page; 00:50:28 FORM_SUBMIT -> career?_s.crb -> portalcareer?_s.crb (the reported URL); 00:51:05 and 00:51:33 RELOAD x2; 00:55:20 back.
  implication: two separate baesystems popups and two separate SF tabs. The register/portalcareer chain is in the second SF tab. The person reloaded twice trying to get the fill.
- timestamp: 2026-11-28T12:18:00Z
  checked: Sessions/Tabs_13440297827295700 (recently-closed tabs) and Sessions/Session_* (open tabs), parsed with scratchpad/snss.py
  found: CLOSED tab 1421667482 = baesystems listing, closed 00:47:41.3; CLOSED tab 1421667483 = SF careers?career_ns=job_application, closed 00:47:43.8. STILL OPEN: 1421667479 LinkedIn 4492092001, 1421667484 baesystems listing (second popup), 1421667485 SF tab whose history is job_application -> requestParams (login) -> career?_s.crb -> portalcareer (the register chain).
  implication: matches the app's code path exactly. 1421667482 closed ~1.5 s after the 00:47:40 SF tab opened = APPLY_WAIT_MS then _adopt's old.close() (autofill.py:406-409), so the app clicked Apply on the first baesystems popup itself. The SF tab it adopted (483) closed 2.5 s later (person or site); _reap fell back to the LinkedIn board tab (autofill.py:207-212). The second baesystems popup (484) was then re-adopted from the board, but clicked_apply was never reset (autofill.py:400-404), so the app did not click Apply; the person did at 00:48:02, opening SF tab 485 with slot.apply_at None, which _adopt refuses (autofill.py:383). Slot stayed on 484 (no form) -> REASON_NO_FORM after 30 s. Tab 485, where the person registered, was never scanned or filled, and its in-tab bar got null from the binding (no bar).
- timestamp: 2026-11-28T12:20:00Z
  checked: autofill.js labelOf / scan / hasPassword; autofill.py _signature/_fill_pass frame loops
  found: labels are read from aria-labelledby, <label>, aria-label, placeholder, name, id; every frame is scanned; signature re-scan every 2 s.
  implication: frame handling, label extraction and re-scan after login are not what stopped the fill in this session; the tab was simply never tracked.

- timestamp: 2026-11-28T12:40:00Z
  checked: local fixture repro (scratchpad/repro_sf.py, uses api/test_autofill.py server, headless Chrome)
  found: board tab -> person opens employer popup A -> app clicks Apply, adopts B (/sf_job), closes A; B closed -> slot back on board tab, clicked_apply still True; person opens employer popup C -> adopted, board False, apply_at None, app does NOT click Apply; person clicks Apply on C -> tab D, goes on to /form_b: "D tracked? False | slot page: /emp_listing | D first name: '' | D tagged fields: 0".
  implication: deterministic reproduction of the session: the form tab is never adopted, scanned or filled.
- timestamp: 2026-11-28T12:45:00Z
  checked: falsification variant (scratchpad/repro_sf_gate.py): identical, except slot.apply_at set just before the person's click on C
  found: "D tracked? True | slot page: /form_b | D first name: 'Ada Lovelace' | D tagged fields: 7 | status: ready"
  implication: the apply_at gate in _adopt (autofill.py:383) is the single thing that stops D being filled; once a tab is tracked the normal fill works.

## Resolution

root_cause: "The tab the person registered and logged in on was never tracked by the job's slot, so nothing scanned or filled it. _adopt (api/autofill.py:379-410) adopts a new tab for a non-board slot only inside the 30 s after the app's OWN Apply click (gate at line 383: slot.apply_at is None -> return). clicked_apply is one-shot per job and is not reset when the slot re-adopts a fresh employer popup from the board tab (lines 400-404), so the app does not click Apply on the second popup. In this session: the app clicked Apply on the first baesystems popup, adopted the SF tab and closed the listing (482 closed 00:47:41); that SF tab closed 2.5 s later (person or site) and _reap (lines 207-212) put the slot back on the LinkedIn tab; the person's second LinkedIn Apply popup (484) was re-adopted with clicked_apply True; the person clicked Apply there themselves, which opened SF tab 485 with apply_at None, so _adopt ignored it. Slot stayed on the baesystems listing -> REASON_NO_FORM. AND-gate: person-opened popup ignored (apply_at gate) AND one-shot clicked_apply survives re-adoption, triggered by the first adopted tab closing."
fix: "api/autofill.py _adopt: the non-board adoption gate is now 'no form and no password, whoever clicked' (an unscanned page, slot.sig None, keeps the job; person popups must be public non-board http tabs); clicked_apply is reset when the board hands over a fresh employer tab, so it gets its own Apply click."
verification: "New live test test_popup_after_board_fallback (RED on unchanged code at the reopened-employer-popup wait, GREEN after). Full api/test_autofill.py: ok 71 tests, live browser ok; api/test_api.py: ok 71 tests."
files_changed: [api/autofill.py, api/test_autofill.py]
