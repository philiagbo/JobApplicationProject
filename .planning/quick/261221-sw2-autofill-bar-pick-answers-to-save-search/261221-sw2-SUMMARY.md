---
quick_id: 261221-sw2
slug: autofill-bar-pick-answers-to-save-search
date: 2026-12-21
status: complete
---

# Autofill bar: pick answers to save, search the answers panel, page monitoring switch

- **Save my answers** shows the answers typed on the page with tick boxes and a Save ticked answers button. Unticked questions are kept
  in `Slot.unsaved` and skipped by `_capture`, so Submit and Mark as applied do not save them for that job. A job whose list was never
  opened still saves everything at Submit, as before.
- **Show answers** has a search box; every word typed must appear in the label or the answer. The bar's host stops key and focus
  events, so the site's shortcuts and focus traps do not see them.
- **Page monitoring.** Job Helper's window announces itself as automated (`navigator.webdriver`), because it is started with a
  debugging port. That is why CV-Library blocked its login page. Turning monitoring off restarts the window as a plain browser through the
  Google sign-in code path (`autofill._plain_window`), so sites see an ordinary browser. The switch is on the Apply queue page and on the bar.
  `browser._plain` tells this window from a Google sign-in, so closing it never marks that Setup step done.

Not done: the app does not hide the flag while it fills forms, because that would hide automation from sites. Turning monitoring back on
closes the plain window with its tabs; it does not reopen the page the person was on.

Tests: `test_monitoring_switch`, `test_bar_pick_answers` (test_autofill), `test_queue_monitoring_switch` (test_ui_smoke). The bar's
search, tick boxes and switch were driven in a headless Chrome with a stand-in binding; the bar is in a closed shadow root, which the
test files cannot reach.
