---
phase: quick-261221-wc2
plan: 01
subsystem: autofill
tags: [dropdowns, react-select, hibob, combobox]
status: awaiting-owner-check
requirements: [quick-261221-wc2]
key-files:
  created:
    - api/tests/form_widgets.html
  modified:
    - api/autofill.js
    - api/autofill.py
    - api/test_autofill.py
    - .planning/HANDOVER.md
    - .planning/STATE.md
commits: 1
note: committed at the owner's request as 0e8ea5f; the real-form check by the owner is still pending
actuals:
  tasks: 3
  commits: 1
---

# Quick 261221-wc2: script-built dropdowns filled from saved answers

**Greenhouse's react-select and hibob's bob select are now filled from saved answers. The app opens the dropdown, finds the option
(typing the answer into the dropdown's own search box if needed), clicks that one option, closes the list and checks the control shows
it. Any failure leaves the dropdown red and closed, and it is not tried again on that page.**

## What changed

- `api/autofill.js` (reads and tags only, never clicks):
  - `POPUP_BUTTON`: a `[role=button][aria-haspopup]` inside a form is now a widget field (hibob). Inside a form only, so a site's menu buttons stay out.
  - `dropdown(el)` and `scan()`'s new `dropdown` flag: a single-choice dropdown (combobox input or div, popup button). Rich text, date pickers, multi-selects and checkbox groups are not.
  - `shownValue(el)` and `isEmpty`: a dropdown is empty when it shows nothing or a placeholder ("Select...", "Choose", "Start typing"). For a combobox input this means its value, or the text up to three levels around it, stopping at a label, an `aria-live` region or another field (react-select shows the choice in a sibling). This also fixes the old ponytail note: a required div combobox the person had set kept the job in needs_input.
  - `popups()` and `items()`: fields inside an open, visible list (the element an expanded control names, or a CDK overlay pane with a list) are never scanned. hibob's search box never becomes a field.
  - `widgetOpen(i)`, `widgetBox(i)` (tags the focused text box, only when it is the field or inside its popup), `widgetOptions(i)` (options only from the list that the expanded field or focused search box names, tagged `data-jh-opt-pick`), `widgetValue(i)`.
- `api/autofill.py`:
  - `plan_field`: a dropdown with a saved-answer hit returns `pick`; without one it stays red and is `unanswered` when required. Other widgets stay red as before.
  - `_pick(frame, i, answer)` and `_match_option`: click, match with `core.map_option` against the options shown, else type up to 60 characters into the tagged box and match again (waits up to `WIDGET_WAIT_MS` = 2 s each time, and stops early once the list stops changing), click the one tagged option, press Escape only if a list is still open, then compare words with the shown value.
  - `_act` returns what went in; `_fill_pass` puts widgets last in each frame, makes a pick amber when the option text differs from the answer, and adds a failed pick to `slot.cleared`. `"pick"` is in `FILL_ACTIONS`, so a dropdown the person empties is never filled again (D-11).
- `api/tests/form_widgets.html`: react-select stand-in, two bob stand-ins (yes/no, and a country list that shows only 4 matches at a time), a phone country list always in the page, a hidden always-expanded phone search (as intl-tel-input has), a built-in select, and counters for opens, phone-list clicks and Escape presses.

## Deviations from the plan

1. **Options are read before typing.** The plan typed first. Typing "No, I do not" into a yes/no list would filter "No" out, so the app looks at the options shown first and types only when the answer is not among them (needed for hibob's country list, where only part of the list exists in the page at once).
2. **`core.map_option` instead of `core.find_answer` in `_pick`.** `plan_field` has already matched the question; `map_option` is the option step of `find_answer`, with the same thresholds.
3. **The post-pick check compares words, not the full text.** On the real Greenhouse form the "Country" dropdown is the phone country code: after picking "United Kingdom +44" it shows "+44". It passes when one side's words are all in the other's.
4. **Hidden expanded elements are ignored.** On the real Greenhouse page intl-tel-input's hidden search box says `aria-expanded="true"` all the time. Without the visibility check every pick pressed Escape, and fields inside that hidden list would have been skipped. Added to the fixture and to the tests (the Escape counter): the test fails without the fix.
5. The unit checks are in `test_plan_field_order` (the existing `plan_field` test); there is no separate `test_plan_field`.
6. Two existing tests changed on purpose: `test_plan_field_order` (a dropdown with a saved answer is now picked) and `test_rules_live` (the required "Country" div combobox now goes to the Questions box).

## Tests

- New: `test_widget_scan`, `test_widget_pick`, `test_widget_no_match`.
- `api/test_autofill.py`: 104 tests pass (run in 4 parallel parts). `api/test_core.py`: 111 pass. No headless browser was left running afterwards.

## Real-form check (headless Chrome, made-up answers, nothing submitted, no application POST seen)

| Form | Field | Result |
|---|---|---|
| Greenhouse, GitLab 8985068002 | Country (phone country code) | filled: "United Kingdom +44", shows "+44", amber |
| | Are you fluent in Dutch? | filled: "No" |
| | What is your current country of residence? | filled: "United Kingdom" |
| | 8 other dropdowns with no answer | red, empty |
| hibob, Nucleus Junior AI Developer | Country | filled: "United Kingdom" (found by typing) |
| | Do you have any criminal convictions? | filled: "No" |
| | Have you ever had any issues with your credit record? | filled: "No" |
| | Unlabelled dropdown next to desired salary (named by its id) | red, empty, not required |

All lists were closed afterwards and a fresh scan read the filled dropdowns as filled.

## Owner check (pending)

Restart Job Helper. Open the Nucleus Financial (hibob) job from the Apply queue and click through to the form. Country and the yes/no
questions with saved answers should show the right choice, outlined amber or with no outline; the rest stay red and empty. Nothing is
submitted. Reply "approved", or list the fields that came out wrong.
