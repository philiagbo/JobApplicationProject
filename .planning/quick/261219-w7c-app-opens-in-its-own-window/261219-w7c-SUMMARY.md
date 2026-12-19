---
status: complete
commits: [3e8ba9f]
---

# Quick task 261219-w7c: Job Helper opens in the same window as the applications

**Change**
- Starting the app opens its page in the job browser's window (`POST /api/window`, `autofill.open_app`). A second start brings the
  same tab back as it was. Without Edge or Chrome it opens in the default browser, as before.
- Queued jobs open in background tabs, so the person stays on the Jobs page. Continue applying still shows its tab.
- Google sign-in: Job Helper opens in a tab beside Google's page, then comes back on Setup when the sign-in ends.
- Playwright controls every page in that window. Its forced light mode is undone for our page, and deleting a saved answer asks
  on the page, because Playwright dismisses `window.confirm` unseen.
- An idle window that was closed is now noticed when the next job is opened (`autofill._ready`).
- `SwipeDeck` attaches its key listener in a layout effect, which fixes the intermittent `test_swipe_keyboard`.

**Tests:** all eight Python suites (450 tests) and 129 UI unit tests pass on the Mac; the page suite passed three times in a row.
The real app was restarted through `Start.command` and opened in its own window.

**Not checked:** a real Google sign-in from the shared window, and Edge and Windows.
**Known limit:** on a Mac, closing the window during Google sign-in leaves the browser running with no page. Double-click
Start.command to get Job Helper back, then click I've finished signing in.
