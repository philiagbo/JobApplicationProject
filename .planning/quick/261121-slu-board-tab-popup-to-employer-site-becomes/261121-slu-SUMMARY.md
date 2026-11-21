---
phase: quick-261121-slu
plan: 01
subsystem: autofill
status: complete
tags: [autofill, job-board, popup-adoption]
key-files:
  modified:
    - api/autofill.py
    - api/test_autofill.py
requirements: [FILL-01, FILL-02, FILL-06]
commits: 0
note: Nothing staged or committed by instruction; the user approves every commit.
---

# Quick 261121-slu: Board tab popup to the employer site becomes the job's tab

A job-board tab now hands over to the employer's page. When the person clicks the board's own Apply and the board opens the employer site in a new tab, that tab becomes the job's tab. The normal fill loop and the in-tab bar run there. The board tab stays open and untracked.

## Files changed (uncommitted, unstaged)

- `api/autofill.py`
- `api/test_autofill.py`

## What was built

- `_step` returns only for done or submitted slots, then calls `_adopt`, then returns if the slot is still a board slot (D-18, D-19). Before this, `_adopt` never ran for board slots.
- `_adopt` has a board branch. The lower time bound is `slot.started`, and the apply_at / NO_FORM_SECONDS guard does not apply. It skips any page whose URL fails `core.http_url` or is on a board host (blank, error pages, localhost or LAN, other boards). Those stay in NEW_PAGES for the next tick. The `p.opener() == slot.page` test is unchanged. On a match the slot switches to the new tab, `board` becomes False, `started` is reset, `board_page` remembers the old tab, and the old tab is NOT closed.
- `Slot.board_page`: the board tab this slot's tab was adopted from.
- `_reap`: when the adopted tab closes before Submit and the board tab is still open and untracked, the slot goes back to the board tab (board True, needs_input with REASON_BOARD, no requeue, no cooldown). Otherwise it requeues as before (D-03).
- `_step` guard: after the no-form check, a tab on a board host is never scanned, filled or clicked (D-18).
- The `ctx.on("page")` handler is unchanged. It still only appends to NEW_PAGES (Pitfall 1). All new Playwright calls run on the tick.

## Planner decisions as built

- No same-tab switch. A board slot whose own tab navigates off the board is not switched, because that cannot tell an employer site from a sign-in page.
- Fall-back to the board tab. An adopted tab can be a sign-in popup or a page the person closes, and the board tab is still the job's tab.
- Board-host guard in `_step`, so an adopted tab that later reaches a board host is left alone.
- NO_FORM_SECONDS is unchanged. NEW_PAGES entries are timed from the popup's own creation, so the person can read the board page as long as they like. 30 s only has to cover the popup's about:blank, board redirect and employer hops.

## Verification

- Baseline at HEAD: 57 passed.
- `-k board_popup`: 2 passed.
- Full suite: `59 passed in 88.19s (0:01:28)`.
- Gates: `grep -c board_page api/autofill.py` is 4 (needs 3 or more). `grep -c "is_board(slot.page.url)"` is 1. `grep -c "def test_board_popup" api/test_autofill.py` is 2. `git diff --cached --quiet` succeeded (nothing staged).
- The two new tests, `test_board_popup_adopted` and `test_board_popup_falls_back`, cover these cases:
  - the employer popup is adopted and filled to ready, with `state` board False, the board tab open with no bar, and no POST;
  - about:blank, board-host and stranger tabs are not adopted;
  - a board-host page is never scanned or filled;
  - closing the adopted tab returns the slot to the board tab with no cooldown;
  - closing the board tab too requeues it with a cooldown.
- The human check was not run: queue a LinkedIn or Indeed job whose Apply goes to the company site, click the board's Apply, and confirm the employer tab gets the bar and filled fields. The user must restart Job Helper for the change to load.

## Deviations from Plan

None. The plan was executed as written.

## Notes

Nothing was staged or committed. Port 8765, the user's autofill window and `api/data` were not touched. Only the tests' own temp-profile browser was quit.

## Self-Check: PASSED
