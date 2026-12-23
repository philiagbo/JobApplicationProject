---
phase: quick-261223-n9g
plan: 01
subsystem: ui
tags: [ui-review, chips, profile, apply-queue, setup, swipe]
status: complete
requirements: [quick-261223-n9g]
key-files:
  modified:
    - ui/src/components/ChipGroup.tsx
    - ui/src/pages/Profile.tsx
    - ui/src/components/QueueRow.tsx
    - ui/src/pages/Queue.tsx
    - ui/src/components/SwipeDeck.tsx
    - ui/src/index.css
    - api/test_ui_smoke.py
    - api/static/index.html
    - api/static/assets/
    - .planning/HANDOVER.md
    - .planning/UI-REVIEW.md
commits: 1
note: committed as 2b691e3 after the owner approved
actuals:
  tasks: 2
  commits: 1
---

# Quick 261223-n9g: UI tidy-up from the UI review

**Findings #2, #3, #5, #6, #9 and #10 of UI-REVIEW.md, as CSS and small component edits. No new components or dependencies.**

## What changed

- **#2 Chip groups** (`ChipGroup.tsx`, `index.css`): the group's name shows above its chips (`.chip-label`); the group is named by
  it (`aria-labelledby`, same accessible name as before). `.chip-group + .chip-group` has `--space-md` above it.
- **#3 Save details** (`Profile.tsx`): the button and its result message are now inside the Your details section. While there is
  nothing to save, "Nothing to save yet. Change your details or skills first." shows and describes the disabled button.
- **#5 Waiting rows** (`QueueRow.tsx`, `index.css`): a `queued` row renders no status lines. The `aria-live` box stays so the next
  status is announced; `.queue-status:empty` takes no room. `statusLine` is unchanged.
- **#6 Row buttons** (`QueueRow.tsx`, `Queue.tsx`, `index.css`): Continue applying stays `btn-strong`. Apply now is now
  "Open listing myself"; it, Skip job and Mark as applied are `btn-text` (44 px tall, 8 px side padding so all four fit one line in
  the 640 px column). `a.btn-text` keeps its underline. The page hint names the new label.
- **#9 Setup steps** (`index.css`): the chevron is `--fs-display` in `--muted`; a step's summary gets the `--bg` background on hover,
  with matching corners.
- **#10 Swipe hint** (`SwipeDeck.tsx`): shown until the first card is dismissed or added in this visit.
- `api/static` rebuilt.

## Tests

- `test_ui_smoke.py`: the waiting row's status is empty; the link is "Open listing myself"; new checks for the visible "Career
  fields" label, the swipe hint leaving after the first action, and Save details sitting in Your details with its hint.
- Passing: `test_ui_smoke.py` 79, `test_setup.py` 15 (UI build fresh), UI unit tests 141, oxlint (the two existing App.tsx
  warnings). Screenshots of Jobs, Apply queue, Profile and Setup in light and dark were checked by eye. Nothing left running.

## Deviations

- Planned and executed inline instead of through planner and executor subagents; same PLAN, SUMMARY and STATE records.
- Added during execution: the 8 px text-button padding (the longer "Open listing myself" wrapped the row at 1280 px),
  `.queue-status:empty` and the bigger chevron size (`--fs-heading` still looked small).
