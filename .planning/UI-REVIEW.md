# Job Helper — UI Review (retroactive, whole app)

**Audited:** 2026-12-23
**Done:** #2, #3, #5, #6, #9 and #10 in quick 261223-n9g (2026-12-23). The screenshot folder below was temporary and is gone.
**Baseline:** .planning/UI-MAP.md + phase UI-SPECs (04.1, 04.2, 04.3, 06, 07, 08), with the 6-pillar standards where a spec says nothing
**Screenshots:** captured (demo server on 127.0.0.1:8790 with seeded fake data; 6 pages + Jobs list/expanded, 4 widths x light/dark; 72 PNGs) in `/private/tmp/claude-501/s/460335717874/scratchpad/ui-audit/`
**Interaction captures:** Playwright: List toggle, expanding a card, 25 Tab presses on each page (`focus.json`). Hover and drag were not captured.

## Pillar Scores

| Pillar | Score | Key finding |
|---|---|---|
| 1. Copywriting | 3/4 | Clear, plain verbs. Queue rows repeat the same status sentence 7 times |
| 2. Visuals | 2/4 | The filters push the job card, and on a phone the Apply/Dismiss buttons, below the fold |
| 3. Color | 3/4 | Tokens used throughout and dark mode is complete. Two primary styles (accent and black) compete |
| 4. Typography | 4/4 | 4 sizes and 2 weights from the variables. No stray values |
| 5. Spacing | 3/4 | Token scale followed. Chip groups have no gap between them, and Save details sits outside its panel |
| 6. Experience Design | 3/4 | Focus is visible everywhere and the tab order is logical. The Profile page has 20+ separate Save buttons |

**Overall: 18/24**

## Prioritised findings

| # | Sev | Page | What the person sees | Screenshot | File:line | Smallest fix |
|---|---|---|---|---|---|---|
| 1 | high | Jobs (swipe) | On a phone the card starts at about 700px. Dismiss/Apply and the card's pros are off-screen, so the main task needs a scroll every time | jobs-light-375.png | ui/src/components/FilterBar.tsx:17-23, index.css:267 | Put the two chip groups inside `<details><summary>Filters</summary>` (closed by default when nothing is selected). This uses a native element, as Setup already does |
| 2 | high | Jobs, Queue | The career-field chips and the site chips run together with no heading. "All jobs" and "All sites" look like one set of choices, and a long field name wraps into the next row | jobs-light-1440.png | ui/src/components/ChipGroup.tsx:19 | Render `label` as a visible `<p className="hint">` above each group and add `.filter-bar .chips + .chips { margin-top: var(--space-md) }` |
| 3 | high | Profile | "Save details" sits *outside* the Your details panel, looks greyed out (disabled until a change is made) and is far from the Skills hint that tells you to use it | profile-light-768.png | ui/src/pages/Profile.tsx:162 | Move the button inside the details section. When disabled, keep it visible with a "No changes" hint |
| 4 | medium | Profile | Saved answers: 20 cards, each with its own Save/Delete. The page is about 5700px tall at 768 | profile-light-768.png | ui/src/components/SavedAnswers.tsx | Collapse each answered card to one line (`<details>`), or put the whole list in a collapsed section. Do not add a new component |
| 5 | medium | Queue | Every waiting row says "Waiting / Not open. Click Continue applying to open it." The heading already says Waiting (7), so this is noise across 7 cards | queue-light-1024.png | ui/src/components/QueueRow.tsx:51 | Hide the status lines when the status is waiting (the section heading covers it) |
| 6 | medium | Queue | Four buttons of the same size on every row. "Apply now" and "Continue applying" read as near-synonyms, and the difference is only in the intro text | queue-light-1024.png | QueueRow.tsx actions, index.css:394 | Make "Apply now", "Skip job" and "Mark as applied" `btn-text` (secondary), leaving one strong CTA. Consider renaming "Apply now" to "Open listing myself" |
| 7 | medium | All | Two "primary" styles: selected toggles and chips are accent blue, while Apply/Continue are black (`btn-strong`). The eye goes to the "✓ Swipe" toggle and "✓ All jobs" before the Apply button | jobs-light-1440.png | index.css:156-158, 295 | Selected chips and toggles: `background: var(--surface); border-color: var(--accent); color: var(--text)` with an accent bottom border. Keep fills for real actions |
| 8 | medium | All (375) | The nav wraps to 2 rows (about 135px of chrome), and Dashboard/Profile/Settings drop to a second line, which looks like a separate menu | jobs-light-375.png | index.css:44-81 | At <480px: `nav { flex-wrap: nowrap; overflow-x: auto }` and hide `.brand`, or reduce the padding of `nav a` |
| 9 | medium | Setup | The disclosure chevron is a tiny "▸" glyph at 14px on the right, so steps don't look clickable | setup-light-375.png | index.css:452 | Give `.step-chevron` `font-size: var(--fs-heading)` and `color: var(--muted)`. Add `.step summary:hover { background: var(--bg) }` |
| 10 | low | Jobs (swipe) | The keyboard and drag hint sits under the buttons in muted 14px text and repeats on every card | jobs-light-1440.png | ui/src/components/SwipeDeck.tsx:82 | Show it only on the first card (or once per session) |
| 11 | low | Setup | The skip notice ("You skipped setup earlier…") sits between the progress count and step 1 with no gap | setup-light-375.png | index.css:417 | `.setup-skip { margin-bottom: var(--space-md) }` is present, but the hint sits directly against the list. Add a margin to `.steps` |
| 12 | low | Desktop (1440) | Content is capped at 720px, and about 70% of the screen is empty on Dashboard and Queue | dashboard-dark-1440.png | index.css:93 | Optional: `main { max-width: 960px }` for /dashboard and /queue only (a `.page-wide` class). Reading width is fine elsewhere |

No finding contradicts the product rule: no Submit control exists, and the Queue copy says "You check it and click Submit yourself".
Spec check: finding 7 conflicts with the 04.2/04.3 intent that the accent is reserved for the selected/active state, *and* it competes with the CTA. Check 04.3's "Apply" CTA colour before changing it.

## Detailed notes

**Copywriting (3).** The labels are specific ("Continue applying", "Dismiss job", "Turn off page monitoring") and the empty/notice copy is plain. Problems: repeated status copy (#5), and "Apply now" vs "Continue applying" is ambiguous (#6).

**Visuals (2).** The swipe card has a clear focal point, but it sits below roughly 400px of filters at every width (#1, #2). The Queue and Profile pages are long, uniform stacks with no hierarchy (#4, #6).

**Color (3).** All colours come from the variables, with no hardcoded hex outside `:root`. Contrast was computed from the tokens: muted #6b6375 on surface #f5f5f7 is about 5.3:1, and on bg about 5.8:1. In dark mode, #9ca3af on #1f2028 is about 6.6:1. All pass AA. The accent is spread over every selected chip and toggle, which dilutes it (#7).

**Typography (4).** Only `--fs-label/body/heading/display` and the 400/600 weights are used.

**Spacing (3).** The token scale is used consistently. Gaps are missing between the chip groups and around Save details (#2, #3, #11).

**Experience Design (3).** On every page the Tab order is: skip link, brand, nav, then page controls in visual order. Every element showed a 2px solid focus outline (focus.json, focus-*.png). The Setup summaries are keyboard reachable. Reduced motion is respected. The penalties are the Profile save model (#3, #4) and the queue action overload (#6).

## Files Audited
ui/src/index.css, ui/src/App.tsx, ui/src/pages/{Jobs,Queue,Profile}.tsx, ui/src/components/{FilterBar,ChipGroup,JobCard,SwipeDeck,QueueRow}.tsx, api/test_ui_smoke.py (seed_demo)
