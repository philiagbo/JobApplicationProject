# Phase 5: Autofill Worker - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-11-20
**Phase:** 5-Autofill Worker
**Areas discussed:** Browser window & logins, Listing page → form, What counts as Submit, Restarts & LinkedIn/Indeed panel

---

## Browser window & logins

| Question | Options | Selected |
|----------|---------|----------|
| Window behaviour | One visible window / Window per application | One visible window |
| Remember logins | Saved app profile / Person's own profile / Fresh each time | Saved app profile |
| Person closes a tab | Back to queued / Mark skipped / You decide | Back to queued |
| Auto-start | Opens on its own / Start button | Opens on its own |

## Listing page → form

| Question | Options | Selected |
|----------|---------|----------|
| Reach the form | Click Apply then fill / Fill when form appears / Only if URL is a form | Click Apply then fill |
| Multi-page | Fill each page it sees / First page only / Click Next itself | Fill each page it sees |
| Login wall | needs_input and wait / Fill login form | needs_input and wait |
| Apply opens new tab | Follow it, same slot / Keep both | Follow it, same slot |
| Pre-filled fields | Leave alone / Overwrite | Leave alone |
| Outlines | Red unknown + amber fuzzy / Red only | Red + amber |
| Ready rule | Required fields only / Every visible field | Required only |
| Unanswered logging | Required only / Every unfilled field | Required only |
| Custom widgets | Native only / Try common widgets | Native only |
| Cover letter file input | Text box only / Generate file | Text box only |
| No CV uploaded | Outline red, needs_input / Don't start | Outline red |
| Reed apply | Copy-paste panel / Fill / You decide | Copy-paste panel |
| CV-Library, Totaljobs | Copy-paste too / Fill them | Copy-paste too |
| Iframes | Same-tab iframes / Main page only | Same-tab iframes |
| No form in ~30 s | needs_input, keep tab / Back to queued | needs_input, keep tab |

## What counts as Submit

| Question | Options | Selected |
|----------|---------|----------|
| Applied signal | Final submit not Next / Any submit / Person confirms | Final submit not Next |
| Capture | Fields app couldn't fill (+ amber edits) / Every field | Fields app couldn't fill |
| Conflicts | Newest wins / Keep old | Newest wins |
| Tab after submit | Leave open, free slot / Close after a few seconds | Leave open, free slot |
| Backup button | Injected bar in tab / In the app (Phase 6) | Injected bar |
| Missed script submits | Accept, bar covers it / Watch confirmation pages | Accept, bar covers it |

## Restarts & job-board panel

| Question | Options | Selected |
|----------|---------|----------|
| On restart | Reset to queued, refill / Keep status | Reset to queued |
| Panel location | Injected bar in tab / In the app | Injected bar |
| Job-board status | needs_input / ready | needs_input |
| Counts toward cap | Yes / No | Yes |

## Claude's Discretion

- needs_input reason storage, cap setting name/range, Apply/submit word lists, required-field detection, thread interleaving, fixture forms and the human check.

## Deferred Ideas

- Skip button on the bar (Phase 6, QUEUE-04).
- Cover-letter file generation; custom widget filling.
- A queue UI page (no roadmap phase yet).
