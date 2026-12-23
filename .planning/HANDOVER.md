# Handover

**Updated:** 2026-12-23. Read this first when picking the project up.

Job Helper is a local app that finds jobs, ranks them and fills in applications. The person reviews each one and clicks
Submit; the app never does. Every phase in [ROADMAP.md](ROADMAP.md) is built and on `master`. What is left is mostly checks
that need a person, real accounts or a real Windows PC.

## What changed on 2026-12-23

| Change | Notes |
|---|---|
| LinkedIn "apply now" alert emails are read | `/gsd-fast`. Each card in these emails is a link that wraps the title in a second link to the same job; the reader ended the card at the inner link, so every card was empty and the LinkedIn reader crashed (IndexError), losing that email's jobs. A link inside the card's own link is now part of the card, and a job link with no text is skipped by the LinkedIn, CV-Library and Totaljobs readers. Checked on the real email (4 jobs); test_gmail (53) and test_watcher (63) pass |
| The autofill bar stays on application pages | `quick/261223-q72-*`. After Sign in to Google or Turn off page monitoring, a late "window closed" event from the old window made the app drop the new window without disconnecting it, then connect to it again. The old connection answered every bar poll with nothing, so the bar vanished from every tab, including pages with fields to fill. Seen live: two connections from the app to one window, and every tab's state call answered with null. A closed signal now only counts for the window it came from, and a dropped window is disconnected (the window stays open) |
| Google help links open in the person's own browser | `quick/261223-oq1-*`. Since Job Helper's page moved into the job window (commit 3e8ba9f), the help links in Setup and Settings opened tabs in that window, which has a debugging port, and Google refused sign-in there ("This browser or app may not be secure") on the 2-Step Verification and App passwords pages. Those links now ask the new `POST /api/open-own` (web links only) to open them in the everyday browser, and open a new tab if that fails. The Gmail "How to make one" and Reed "Get a free key" links in Settings do the same. Job listing links still open in the job window. Signing in to Google for applications is still the Sign in to Google button in Settings |
| CV skills are read from PDF uploads | `quick/261223-o38-*`. PDF text has layout leftovers that Word files do not, so PDF CVs gave junk or missing skills. Bullet symbols (including Word's, which come out as `\x00`) are removed, a letter-spaced `S K I L L S` heading is found, one-word headings such as ACCOMPLISHMENTS and HOBBIES end the list, and a skills line wrapped by the page width is joined back (Power BI, not Power / BI) |
| UI tidy-up from the UI review | `quick/261223-n9g-*`, findings #2, #3, #5, #6, #9 and #10 of [UI-REVIEW.md](UI-REVIEW.md). The chip groups on Jobs and the Apply queue show their names (Career fields, Job sites) and have space between them. Save details on Profile sits inside Your details and says when there is nothing to save. Waiting rows in the Apply queue no longer repeat "Waiting / Not open…". Each queue row has one strong button, Continue applying; the others are text buttons, and Apply now is now Open listing myself. Setup steps have a bigger arrow and light up on hover. The swipe hint goes after the first card is moved |
| Not done from the review | #1 and #8 (phone widths: the app runs on a desktop), #4 (saved answers as one-line rows), #7 (outlined chips: may conflict with the 04.3 UI-SPEC, check first), #11 and #12 |

## What changed on 2026-12-22

| Change | Notes |
|---|---|
| Closing a job's application tab skips the job | `quick/261222-020-*`. Before, it went back to the Apply queue as Waiting. The app waits one tick and skips the job only if the window still has another tab open. Closing the whole window, or its only tab, still puts every open job back as Waiting. A skipped job can be undone to Waiting from the Apply queue |
| The bar's Skip job is now Add to queue | Asks once, then puts the job back in the Apply queue as Waiting and closes its tab. Nothing reopens it until Continue applying |
| The job cards' Add to queue button says Apply | List and swipe cards, and the swipe stamp. Same action as before |

## What changed on 2026-12-21

| Change | Notes |
|---|---|
| New job source: Adzuna | Phase 9, `phases/09-adzuna-job-source/`. Each person connects their own free key in Setup step 4 or Settings, so Gmail is now step 5. Connected with a real key; the rest of the real-account check is step 2 below |
| Companies to watch | Up to 10, picked inside the Adzuna panel. Each gets its own Adzuna search, and its jobs from any source gain 10 points |
| Distance counts in the score | `quick/261221-dst-*`. From +10 within 5 miles to -30 over 15. Places are looked up once with postcodes.io, which is sent only the place |
| The CV match counts for more | `quick/261221-cvm-*`. Up to +20 for skills found, up to -15 when a full description has none. Scores start at 40 instead of 50, so they are lower than before |
| Autofill works after a job board in the same tab, and on forms that rebuild themselves | Commit b6fb1b9. Google, Microsoft and Apple sign-in pages are left alone |
| Autofill reads the page's name, email and phone hints again | Commit db3629b. Broken since 2026-12-19 |
| Skip job on the bar of an application page | Commit e15dd22 |
| The bar: tick which answers to save, search Show answers, and a page monitoring switch | `quick/261221-sw2-*`. Monitoring off restarts the window as a normal browser, because a site can tell Job Helper's window is automated (`navigator.webdriver`) and CV-Library blocked it. The switch is also on the Apply queue page |
| Indeed "job match" emails in their new layout are read again | `quick/261221-uzf-*`. Job 483, "This is a bad match", was Indeed's feedback link read as a job |
| CV-Library opens in the person's own browser | `quick/261221-v80-*`. CV-Library blocks Job Helper's window even with page monitoring off, because the plain window shares its profile; Safari loads the same pages. When a job's tab reaches cv-library.co.uk, also through an Adzuna ad or a popup, the app opens that page once in the person's everyday Edge or Chrome window (`browser.open_own`: the browser started with no profile folder; on a Mac, asking for the default browser could pick Job Helper's own Chrome). Checked on the Mac: the job loaded in the everyday Chrome. The bar and Apply queue say to apply there and click Mark as applied. Other sites can be added to `core.OWN_BROWSER_DOMAINS` |
| The bar can be dragged by its title line, it follows a board's application tab, Show answers is on every application tab, and each saved answer there has Remove | `quick/261221-u39-*`. On Totaljobs the application opened in a new tab without the bar, which looked like the bar disappearing |
| Dropdowns built from scripts are filled from saved answers | `quick/261221-wc2-*`. Greenhouse's react-select and hibob's bob select. The app clicks the dropdown, types the answer into its own search box when the option is not shown, clicks one option and checks that the dropdown shows it. Otherwise it stays red and is not tried again on that page. Amber when the option is worded differently from the saved answer (Greenhouse shows "United Kingdom +44"). A required dropdown with no saved answer now goes to the Questions box with a text box. Checked headless on the real Greenhouse (GitLab) and hibob (Nucleus) forms: Country and two yes/no questions on each were picked, and nothing was submitted |

**Adzuna's limits.** The free allowance is not published, so the app assumes about 1,000 searches a month: a check every 12 hours or more, at most 20
searches a day for checks and 30 calls in all. They are constants at the top of `api/watcher.py`. Adzuna's terms call the free plan an
evaluation, so it could be limited one day; everything else works without it.

**Adzuna's own application form is never filled.** Some Adzuna ads open an "Apply" form on adzuna.co.uk instead of the employer's site.
The app leaves it alone like every job board (09-SPEC: no fill on that host), and the person copies answers from Show answers on the bar
and uploads the CV by hand. The owner reported it on 2026-12-21 and chose to keep the rule.

## What changed on 2026-12-19

| Change | Notes |
|---|---|
| Job Helper opens in its own Edge or Chrome window, with applications as tabs beside it | `quick/261219-w7c-*`. The default browser is only the fallback |
| Closed jobs are removed by themselves | `quick/261219-x2e-*`. They get the status `expired` and are never deleted |
| Apply queue: newest first, job site filter, Apply now, and a message when no browser can start | `quick/261219-k4r-*` |
| Skip job asks before closing an open tab; hidden CV upload fields are filled or flagged; new briefcase icon | `quick/261219-k4r-*` |
| A dropped connection to the window no longer turns the page white | Commit e877383. Needs Playwright 1.60, so the next start after an update installs it and needs internet |

## What to do next, in order

1. **Automated Windows tests.** None of the 2026-12-19 or 2026-12-21 changes have run on Windows, and the first set changes how the app
   starts. Run them before step 6; the commands are under "How to work on it".
2. **Finish the owner's checks** in the list below. Phase 9 is marked complete once they pass.
3. **Look at the window on the Mac:** its Dock icon should be the blue briefcase and its toolbar blue. Then try Google sign-in from
   Settings with a real account: sign in, click I've finished signing in on the Job Helper tab, and the window should come back on
   Setup with the step done.
4. **Autofill demo on the Mac** (Phase 5, never recorded as done). Stop the app, then run
   `.venv/bin/python api/test_autofill.py --demo`. Steps are in `phases/05-autofill-worker/05-UAT.md`.
5. **Retry a real SuccessFactors application** (Phase 6, `06-UAT.md` test 4). The fix passes on local pages only. Also check
   that the Questions box has nothing chosen before you act.
6. **Real Windows PC** (Phase 7, `07-07-PLAN.md` Task 4; use `master` where it says `phase-4`). Watch the download and Python
   installer warnings, finish every Setup step with real accounts, then repeat the autofill demo with Edge. Check that Edge shows the
   blue toolbar; the taskbar icon stays Edge's.
7. **Indeed and LinkedIn alerts:** no Indeed job has ever been stored, and the last new LinkedIn one came on 2026-11-27. The reader works on
   the sample emails and reports no errors, so check that the alerts still reach the Gmail inbox (search `from:indeed.com`).
8. **Swipe view** (Phase 4.3): a second click while a card flies off does nothing, and so does removing the card mid-flight.
9. **Paperwork:** no verification report for Phases 4.1, 4.2 and 7, and no summary for plan 07-07. Phase 9 has no verification report
   either, and ROADMAP and REQUIREMENTS still show it as not started.

## Checks waiting for the owner

Asked for on 2026-12-21 and not reported back yet. Restart Job Helper first: the version from before the update keeps running until then.
The answer-picking and moving-the-bar checks are for the bar changes made in the evening (`quick/261221-sw2-*`, `quick/261221-u39-*`). The CV-Library check is for `quick/261221-v80-*`. The dropdown check is for `quick/261221-wc2-*`. The tab-closing check is for `quick/261222-020-*` (asked for on 2026-12-22). The UI check is for `quick/261223-n9g-*` (asked for on 2026-12-23). The Google link check is for `quick/261223-oq1-*` and the PDF CV check for `quick/261223-o38-*` (both asked for on 2026-12-23). The bar check is for `quick/261223-q72-*` (asked for on 2026-12-23).

- [ ] **Tidy the skills on the Profile page.** Delete entries that are not skills, such as "PROJECT HIGHLIGHTS" and "PROFESSIONAL EXPERIENCE". Add
      project management skills if Project Manager jobs should rank well.
- [ ] **Scores.** Wait a minute or two for the distances. Jobs that are close and match the CV should be at the top, with reasons such as "12 miles away".
- [ ] **Listings.** Open listing shows the right job for five Adzuna cards.
- [ ] **Companies to watch.** In Settings > Adzuna, click two suggestions and add one company by name. After about three minutes, any matching jobs show
      "One of the companies you watch". Say whether the suggestions are useful: they cover the whole UK, not only the person's area.
- [ ] **Repeats.** Press Check now twice. No job appears twice.
- [ ] **Autofill after Adzuna.** Open the Greenhouse job from the Apply queue and click through from Adzuna. Name, email and phone should fill within a
      few seconds, and dropdowns that have saved answers too. If nothing fills, note what the bar says. Also check that the CV uploads, which was never tried there.
- [ ] **Adzuna's limits.** Note any limit shown in the Adzuna account. The day after, compare its usage figure with the app's 30 a day.
- [ ] **Adzuna's industry question.** Setup says the industry picked at sign-up does not limit searches. Confirm it: which industry was picked, and does a
      job title from another one find jobs?
- [ ] **CV-Library in your own browser.** Restart Job Helper, open an Adzuna job that leads to CV-Library from the Apply queue, and click
      through. The CV-Library page should open once in your normal browser (Safari), and the Apply queue row should say the site blocks Job Helper's
      window. Apply there, then click Mark as applied.
- [ ] **Picking answers to save.** On a form, type answers into two red fields, click Save my answers, untick one and save. Only the ticked
      one appears under Saved answers on the Profile page, also after Submit.
- [ ] **Moving the bar.** Drag the bar by its title line (✥). It should stay there on the next page and in other application tabs. Then open a
      Totaljobs job from the Apply queue and click its Apply button: the application tab should have the bar, with Show answers.
- [ ] **Removing a saved answer from the bar.** On any application tab, click Show answers, then Remove and Yes, remove on one saved answer.
      It should be gone from Saved answers on the Profile page.
- [ ] **Indeed match jobs.** After the restart, wait for the Gmail check. "Software Developer" at Compliance Group and "Junior AI Developer"
      at Nucleus Financial Group should be on the Jobs page. Click Skip job on "This is a bad match" in the Apply queue; do not open it.
- [ ] **Dropdowns.** Open the Nucleus Financial (hibob) job from the Apply queue and click through to the form. Country and the yes/no
      questions you have saved answers for should show the right choice, outlined amber or with no outline; the rest stay red and empty.
      Say which came out wrong. Nothing is submitted.
- [ ] **Closing a tab skips the job.** Open two jobs from the Apply queue. Close one job's tab: it should leave the Apply queue (skipped;
      Undo puts it back as Waiting). On the other tab click Add to queue on the bar, then Yes, add it: the tab closes and the job is
      Waiting in the Apply queue. The cards on the Jobs page now say Apply.
- [ ] **The tidied pages.** Jobs: Career fields and Job sites are named above their chips; the swipe hint goes after the first card.
      Apply queue: waiting rows show only the title and buttons; Open listing myself opens the listing. Profile: Save details is inside
      Your details. Setup: steps light up under the mouse. Say if anything reads worse than before.
- [ ] **Google help links.** In Setup, open the Gmail step and click 2-Step Verification page, then App passwords page. Each should open as a tab
      in your normal Chrome or Edge window, not Job Helper's, and Google should let you sign in with no "This browser or app may not be
      secure" page. Settings → Gmail → How to make one should do the same.
- [ ] **The bar stays.** Restart Job Helper. Open a job from the Apply queue, then use Sign in to Google in Settings (or Turn off page
      monitoring on the bar) and finish it. Open a job again: the bar should be on its page and stay there while you move between pages.
- [ ] **Skills from a PDF CV.** Upload the CV as a PDF on the Profile page. The skills it adds should be real skills, with no headings such as
      ACCOMPLISHMENTS and no stray symbols in front of them.
- [ ] **Postcode as Location (optional).** Distances are more exact from a postcode than from "London". Try one in Settings and check that Reed still finds
      jobs: whether Reed accepts a postcode was never checked.

## Known gaps in the code

| Gap | Where |
|---|---|
| An ad stored from Adzuna first and from Reed later shows twice; the other way round is caught | `db.insert_jobs` |
| Adzuna cuts descriptions at 500 characters. Without a match on Reed, the person pastes the full text | `core.is_short` |
| An ad that says only "London", or a place postcodes.io does not have (Canary Wharf), gets no distance points | `core.miles` |
| Entries wrongly read as skills by older versions stay on the Profile page until they are deleted by hand | `core.skill_names` |
| Dropdowns built from scripts are filled only when they name their list (`aria-controls` / `aria-owns`) and their options have a role. Workday's own controls, multi-selects, date pickers and lists with no such names are left to the person. Location boxes that search a server get one try with the saved answer. An unlabelled hibob dropdown (the salary currency) is named by its id | `autofill._pick` |
| A job from a board whose saved link is a tracking link, not on the board itself, is filled only if the employer's page opens in a new tab | `autofill._left_board` |
| A CV upload field inside its own hidden box, with no label, is neither filled nor flagged (one behind a styled button or label is handled) | `api/autofill.js`, note above `faceOf()` |
| A form field labelled only "Address" is left to the person, because it can mean line 1 or the whole address | `core.find_answer` |
| Answering in the Questions box replaces an existing saved answer to the same question | `db.save_answer`, 06-REVIEW WR-01 |
| A job queued in the moment the job browser is closed stays Waiting with no tab; Continue applying opens it | `autofill.tick`, 06-REVIEW WR-02 |
| LinkedIn, Indeed and Adzuna jobs cannot be checked for expiry, so they leave the Jobs page 30 days after they were found (a guess) | `db.expire_due` |
| A closed job whose page still answers normally, with no closing date, stays listed | `sources.closing` |
| Reed jobs are only checked for expiry while a Reed key is saved | `db.next_expiry_check` |
| Only alert emails in the Gmail inbox, from the exact sender addresses listed, are read; archived or filtered ones are missed | `alerts.ALERTS`, `alerts.fetch_gmail_alerts` |
| Only one Gmail inbox can be connected. If a person's LinkedIn uses another email, make the connected Gmail LinkedIn's primary email, or forward the alerts with a Gmail forward (or an Outlook Redirect), which keeps LinkedIn as the sender. Connecting more than one inbox was discussed on 2026-12-23 and not built | `alerts.fetch_gmail_alerts`, `watcher.gmail_account` |
| From a PDF CV, skills laid out in a table come out as one skill ("Python SQL Excel"), and a skills line wrapped inside a narrow side column stays split. The known skills setting still finds named skills | `core._extract_skills` |
| If the connection to the window drops, open applications go back to Waiting though their tabs stay open. A drop is the likely cause of the white page seen on 2026-12-19, but it was not confirmed | `autofill._lost_context` |
| On a Mac, closing the window during Google sign-in leaves the browser running with no page; Start.command brings Job Helper back | `autofill.open_app` |
| On Windows the job browser keeps Chrome's or Edge's icon; on both systems so does the Google sign-in window | `browser.set_icon` |
| A Google sign-in window left open while the app restarts is not tracked, and autofill waits until it is closed | `browser.open_signin` |
| A CV-Library page opens in the person's own browser once per job's tab; going back to it in the same tab does not open it again | `autofill._step` |
| Restarting the app stops it following open application tabs; submit there and click Mark as applied | `db.reset_fill` |
| Turning page monitoring back on closes the normal-browser window with its tabs; the page the person was on is not reopened | `autofill.monitoring_off` |
| The bar's position is forgotten when the app restarts | `autofill.bar_pos` |
| Closing the only tab left in Job Helper's window counts as closing the window: that job goes back to Waiting instead of being skipped | `autofill._reap` |
| A popup a board tab opens on the same board takes the job and the bar, even a "similar jobs" page there | `autofill._adopt` |
| Indeed shows Cloudflare's "Just a moment" check in a loop in Job Helper's window; turning page monitoring off should get past it, not yet tried | `browser.launch_visible` |
| Answers typed into a form are saved at Submit unless they were unticked under Save my answers; a job whose list was never opened saves them all | `autofill._capture` |

## What was tested automatically

| Check | Result |
|---|---|
| Mac, all eight Python test files and the UI unit tests | All pass at quick 261221-u39: 591 and 141 tests. For 261221-uzf (the email reader only) core, api, watcher, gmail, details and setup were rerun and pass; autofill, ui_smoke and the UI tests were not rerun. For 261221-v80 (CV-Library in the person's own browser) core (111 tests) and the whole of autofill (101 tests, live browser: ok) were rerun and pass; the other test files and the UI tests were not. For 261221-wc2 (dropdowns) core (111 tests) and the whole of autofill (104 tests, live browser: ok) were rerun and pass, plus a headless check on the real Greenhouse and hibob forms; the other test files and the UI tests were not. For 261222-020 (tab close skips, bar and card labels) core (111), autofill (105), ui_smoke (79), setup (15) and the UI unit tests (141) were rerun and pass; api, watcher, gmail and details were not. On 2026-12-23 all eight files (599 tests) and the UI unit tests (141) pass at 5c97a68, run with the Mac kept awake: runs where the Mac slept failed at random in autofill and ui_smoke. Line coverage 91% (autofill 93% measured with greenlet tracking; browser.py 78%). For 261223-n9g (UI tidy-up) ui_smoke (79), setup (15), the UI unit tests (141) and oxlint were rerun and pass. For 261223-o38 (PDF skills) core (115) and api (113) were rerun and pass. For 261223-oq1 (help links) api (114), setup (15), autofill (105, live browser: ok), the UI unit tests (141) and oxlint were rerun and pass; ui_smoke was not, and the real click is the owner check above. For 261223-q72 (bar) autofill (106, live browser: ok) and api (114) were rerun and pass; the two new tests fail on the old code |
| Mac, fresh clone with `Start.command`, Python 3.9, 3.12 and 3.14 | 32 of 32 passed (2026-12-18). On 2026-12-23 a fresh clone of 5c97a68 from GitHub, started with `Start.command` in a clean environment (Homebrew Python 3.14), installed everything, opened its own Chrome window and served every page; a new user lands on Setup with no console errors. The clone was deleted afterwards |
| Windows, fresh clone with `Start.bat`, Python 3.9, 3.12, 3.14 and the `py` launcher | 40 of 40 passed (2026-12-18, not repeated since) |
| Windows, all eight test files with Edge available | All passed except `test_swipe_keyboard` (2026-12-18). Since fixed, but not rerun on Windows |

These ran on GitHub's Windows Server machines and a developer's Mac, not on a clean home PC. "No internet" and "no Python" were
simulated.

## How to work on it

- **Run:** double-click `Start.command` (Mac) or `Start.bat` (Windows). It opens in the job browser's own
  window, with applications as tabs beside it. The address is http://localhost:8765.
- **Tests:** `.venv/bin/python api/test_<name>.py` for core, api, watcher, gmail, details, setup, autofill and ui_smoke, and
  `npm --prefix ui test`. They never touch your real data. Run autofill and ui_smoke as one process each: split up, they fail or hang at random.
- **After editing `ui/src`:** run `npm --prefix ui run build` and commit `api/static` with it.
- **Job Helper's own page is controlled by Playwright** in that window, so `window.alert` and `window.confirm` are dismissed unseen. Ask on
  the page instead, as `QueueRow.tsx` does.
- **Windows tests:** `git switch windows-test && git merge master && git push`. GitHub then runs
  `.github/workflows/windows-test.yml`, which exists only on that branch. Results are on the repo's Actions page.
- **Your data** is in `api/data/` (database, CV and the job browser's logins) and is never committed. The repo is public.
- **iCloud:** if the project folder is synced, copies such as `index 2.html` can appear in `api/static`. Delete them.

## Branches

| Branch | Use |
|---|---|
| `master` | Everything current |
| `windows-test` | The Windows workflow plus `master` as it was on 2026-12-18; merge `master` before using it |
| `phase-3`, `phase-4` (GitHub) | Old; everything in them is already on `master` |
