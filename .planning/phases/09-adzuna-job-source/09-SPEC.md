# Phase 9: Adzuna Job Source — Specification

**Created:** 2026-12-21
**Requirements:** 7 (ADZ-01 to ADZ-07)
**Status:** Draft, waiting for the owner's approval

## Goal

Someone who has never used an API connects Adzuna from the Setup page without editing a file or saving a form, sees a live job
count that proves it worked, and can pick companies to watch by clicking their names. From then on Adzuna jobs arrive ranked
beside Reed, Remotive and Gmail jobs.

## Background

- **Adzuna was here before.** Plan 02-02 added it on 2026-10-19 and quick task 261021-wez removed it on 2026-10-21 because it was
  "not used yet". No fault was recorded. The old adapter is in commit 4a03ab9 and is the starting point for this one.
- **What it adds.** Reed is one job board and Remotive is remote jobs only. Adzuna searches listings from many sites and employers.
- **Why setup needs care.** Adzuna gives two values (an Application ID and an Application Key), and its sign-up form is written for
  businesses. Organisation name, website, company size and revenue are all required, which would stop most people.
- **Company picking is possible.** Adzuna's API has a `company` search filter and a `top_companies` list of who is hiring for a
  search, so the app can offer names to click.

## What the person sees

**1. Setup, step 4 "Connect Adzuna" (Optional).** The whole step happens here, with no trip to Settings.

> Adzuna searches many job sites at once. It is free for your own job search and takes about five minutes to set up.
>
> 1. Open Adzuna's sign-up page ↗
> 2. Fill in the form. It is written for businesses, so choose these answers:
>
> | Adzuna asks | Choose |
> |---|---|
> | Organisation Name | Your own name |
> | Organisation website | Your LinkedIn page, or any website of your own |
> | Your application of the Adzuna API | Personal job search |
> | Primary Market | UK |
> | Primary industry | The closest to your main field. You can still search for any job |
> | Company size | Personal use so does not apply |
> | Company revenue | Personal use so does not apply |
>
> 3. Activate your account, then log in to Adzuna. Open **Dashboard**, then **API Access Details**. Copy the Application ID, and the
>    Application Key listed under **Application Keys**.
> 4. Paste them here. You can copy both together and paste once.
>
> `[Application ID]` `[Application Key]` **[Connect Adzuna]**

**2. Straight after Connect.** "✓ Adzuna connected. It has 1,204 Data Analyst jobs near Leeds right now."

**3. Companies to watch (optional), directly below.**

> Want jobs from particular companies? Click any to watch them. Job Helper still searches every company either way.
>
> Hiring for your career fields: `[+ NHS · 312]` `[+ Capgemini · 88]` `[+ Lloyds Banking Group · 61]` …
>
> Someone else? `[Company name]` **[Add]**
>
> Watching: `[NHS ✕]` `[Tesco ✕]`

Every click saves by itself. There is no Save button to forget.

**4. Jobs page.** Adzuna jobs look like any other job, with an "Adzuna" link on the card. Jobs at watched companies, from any
source, show "+ One of the companies you watch".

The same panel sits in Settings under **Adzuna**, for changing companies or disconnecting later.

## Requirements

1. **ADZ-01 Connect in one place.** The full connect flow works inside the Setup step.
   - Current: Setup has no Adzuna step. The Reed step sends the person to Settings, where they paste and save.
   - Target: Step 4 holds the sign-up answers above, the two boxes and the Connect button. Settings shows the same panel.
   - Acceptance: Starting on `/setup`, a browser test connects Adzuna without leaving the page. The step then shows done.

2. **ADZ-02 Forgiving paste, live check.** Wrong pastes are sorted out and bad keys are never saved.
   - Current: The Reed key is saved unchecked. A wrong one only shows after the next poll.
   - Target: Pasting text that holds both values fills both boxes. A key pasted into the ID box moves to the key box. Connect runs
     one real search first, saves only if it works, and shows the job count.
   - Acceptance: Rejected keys give "Adzuna did not accept those. Check you copied all of both." and nothing is stored. No
     connection gives a different message. Working keys give the count.

3. **ADZ-03 Jobs arrive and are ranked.** Adzuna jobs go through the same scoring as every other source.
   - Current: Sources are Reed, Remotive and Gmail alerts.
   - Target: One search per career field (UK, newest first, last 30 days, within 25 km of the person's location if set). Jobs with
     no listed salary are kept. A salary Adzuna only predicted is not shown or scored.
   - Acceptance: After connecting, Adzuna jobs appear in `GET /api/jobs` without pressing anything else. A second poll of the same
     ads adds no rows.

4. **ADZ-04 Stay inside the free plan.** The app cannot use up the allowance by accident.
   - Current: Job sites are polled every 60 minutes and after every settings save. Five career fields would mean 120 searches a day.
   - Target: Adzuna has its own timer: every 12 hours, or two hours per search when there are more than 6. Automatic checks and Check
     now stop at 20 searches a day, and all Adzuna calls at 30, so a month can never pass 930. The count and the timer survive a restart. Saving settings only
     triggers a check if career fields, location, minimum salary or companies changed.
   - Acceptance: Tests show 4 searches are due after 12 hours and 10 after 20. A restart does not poll early. At the limit no
     request is sent, and Job sources says "Today's Adzuna searches are used up. Checking again tomorrow."

5. **ADZ-05 Pick companies by clicking.** No exact spelling is needed for the common case.
   - Current: The app has no notion of preferred companies.
   - Target: Up to 12 suggestions, taken from `top_companies` for the first 3 career fields. A typed name is checked with Adzuna
     before it is added. Up to 10 companies. Each one gets its own search, keeping only titles that match a career field. Jobs at a
     watched company from any source gain 10 points and the "One of the companies you watch" pro.
   - Acceptance: One click adds a company, it is still there after a reload, and matching jobs are re-scored. An unknown name says
     "Adzuna has no jobs from that name right now. Check the spelling or pick one above." and is not added.

6. **ADZ-06 Follow the rules already in the app.** Adzuna is treated like LinkedIn and Indeed where it matters.
   - Current: Unknown sources have their pages fetched for the full description and the closing date, and forms on them are filled.
   - Target: The app never fetches adzuna.co.uk pages. The site refused a plain automated request with a 403 on 2026-12-21. Short
     descriptions use the existing Reed lookup, then the paste box. Jobs leave the list after 30 days. Applications open on Adzuna for
     the person, and filling starts once the tab is on the employer's site. An ad already stored from another source is not added again.
   - Acceptance: Tests show no page request to an adzuna.co.uk host, no fill on that host, and one row for the same job from Reed
     and Adzuna.

7. **ADZ-07 Credit and privacy.** Adzuna's terms are met and the keys stay private.
   - Current: Cards say "via Reed" as plain text.
   - Target: Every Adzuna job on Jobs and the Apply queue has an "Adzuna" label of at least 116 × 23 px linking to
     adzuna.co.uk, as the terms ask. Keys never appear in an API response, error, log or page.
   - Acceptance: A browser test measures the label and its link. A test searches every response and log line for the keys.

## Not included

- **Signing up for the person.** Adzuna's form has a reCAPTCHA, and the app never works around those.
- **One key shared by everyone.** The limits are per account and the project is public, so each person uses their own.
- **Greenhouse, Lever and similar.** Still deferred. Adzuna's company filter covers the need for now.
- **Countries other than the UK, category filters, salary statistics, more than the first 50 results.** Not needed yet.
- **Merging jobs when Adzuna's copy was stored first.** The person may see two cards for it. Reed runs first when both are due.

## Constraints

- No new Python or npm packages. Python 3.9 and 3.12.
- After editing `ui/src`, rebuild and commit `api/static` with it.
- No live Adzuna calls in automated tests.

## Checked with a real key

These came from Adzuna's documents or other people's write-ups. The owner ran `probe_adzuna.py` on 2026-12-21.

| # | Assumption | If it is wrong |
|---|---|---|
| 1 | The ID is 8 characters and the key 32, each 0-9 and a-f | Change the paste rule. Pasting each box separately works either way |
| 2 | The link without its tracking part still opens the job | Keep the full link and match repeats on Adzuna's job number |
| 3 | That short link is the same on every search | Same fix as 2 |
| 4 | The `company` filter accepts the names that `top_companies` returns | Use whichever name form the script shows working |
| 5 | `top_companies` returns useful names for a job title | Suggest companies from jobs already found instead |
| 6 | The free plan allows about 1,000 searches a month (not published; other sites say 1,000 or 2,500) | Change the numbers in ADZ-04. Adzuna shows the real limit only in the account |
| 7 | The sign-up form accepts the answers above | Correct the table |
| 8 | "Primary industry" (pick one) does not limit searches. Check: run the script with a job title from another industry | Drop "You can still search for any job" and say what it limits |

**Results, 2026-12-21**

| # | Result |
|---|---|
| 1 | True |
| 2 | Wrong. The link without its query says "Cannot find page". The full link works, but its `utm_source` is the Application ID and `se` changes on every search. `https://www.adzuna.co.uk/jobs/details/<job number>` works and holds neither, so the app stores that. Checked on one ad |
| 3 | No longer needed. The job number was the same for all 50 repeated ads |
| 4 | True for `canonical_name`, for example "Coventry City Council". `display_name` was empty for every company |
| 5 | True, but one job title gave only 5 companies |
| 6 | Not confirmed. The limits in ADZ-04 stay until the owner finds the figure in the account |
| 7 | True, with "Primary industry" added to the table |
| 8 | Not confirmed. 706 jobs came back, but which title and industry were used is not recorded |

**Main risk:** Adzuna's terms say the free tier is "intended for evaluating the API", with paid plans for personal use at higher
volumes. Adzuna could limit long-term free use, which is why it stays optional and everything else works without it.

## Decisions

| Decision | Answer |
|---|---|
| How much a watched company adds to the score | 10 points, the same as fully remote (owner agreed 2026-12-21) |
| Required or optional in Setup | Optional, like Reed (owner agreed 2026-12-21) |
| Where the connect form lives | Both Setup and Settings, as one shared component (recommended) |

## Sources

[Terms](https://developer.adzuna.com/docs/terms_of_service) · [Search docs](https://developer.adzuna.com/docs/search) ·
[Endpoint reference](https://developer.adzuna.com/activedocs) · [Sign-up form](https://developer.adzuna.com/signup), all read 2026-12-21
