---
status: complete
commits: [cd888d6]
---

# Quick task 261219-k4r: browser message, skip confirm, hidden CV upload, Apply queue layout, icon

**Change**
- The Apply queue says when Edge or Chrome cannot start, while jobs are waiting (`autofill.problem`, `GET /api/autofill`).
- Skip job asks first when the job's tab is open. A waiting job still skips in one click.
- A CV upload hidden behind a styled button, label or drop zone is filled. If it stays empty the job needs input, even when the
  site does not mark it required, and the visible button or box is outlined. It never makes a page count as the form.
- Apply queue: newest first within Open now and Waiting, a Sort by dropdown, job site chips, and an Apply now link that opens the
  listing in the person's own browser. The app does not see an application made there, so the person clicks Mark as applied.
- A briefcase icon for the page's tab and the job browser's macOS Dock icon, and a blue toolbar for the job browser.

**Tests:** all eight Python suites (448 tests) and 129 UI unit tests pass on the Mac.

**Not checked:** how the Dock icon looks (Chrome accepted it, but the screen could not be captured), and Edge and Windows.
**Known limit:** Windows keeps the browser's own taskbar icon, and so does the Google sign-in window on both systems.
