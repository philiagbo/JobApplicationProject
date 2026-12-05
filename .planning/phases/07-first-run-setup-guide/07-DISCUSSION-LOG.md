# Phase 7: First-run Setup Guide - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-05
**Phase:** 07-first-run-setup-guide
**Areas discussed:** Start.bat behaviour, Where Setup lives, Required vs optional steps, How 'done' is detected, Help/regressions/README/packaging

Every question was answered with the recommended option unless noted.

## Start.bat behaviour

| Question | Options | Selected |
|---|---|---|
| Where packages go | .venv in app folder / global pip --user | .venv ✓ |
| Python versions | 3.9+ / 3.12 only | 3.9+ ✓ |
| Playwright browser (conflicts with browser.py D-15) | No download, check Edge/Chrome / playwright install chromium | No download ✓ (reword criterion 1) |
| Re-runs | pip when requirements.txt changed / always / only if .venv missing | when changed ✓ |
| Launch | open browser, keep console / hide console | keep console ✓ |
| Already running | just open tab / you decide | open tab ✓ |
| Errors | message + next step + pause / also log file | no log file ✓ |

## Where Setup lives

| Question | Options | Selected |
|---|---|---|
| Placement | /setup + nav, `/` redirects / banner + page / full-screen wizard | /setup + nav ✓ |
| Nav after required done | stays with badge / moves to Settings link | stays ✓ |
| Step layout | expandable rows / all help visible | expandable ✓ |
| Deep links | exact section + Back to Setup / page only | exact section ✓ |

## Required vs optional steps

| Question | Options | Selected |
|---|---|---|
| Required (multi) | career fields, CV/profile, Gmail, Reed | all four ✓ |
| Escape redirect | Skip for now link / no escape | Skip for now ✓ |
| Order | dependency order / fastest wins first | dependency ✓ |
| CV done | CV + name/email/phone / CV only | CV + fields ✓ |
| Search done | field + location / field only | field + location ✓ |

## How 'done' is detected

| Question | Options | Selected |
|---|---|---|
| Job alerts | per board from DB jobs / manual tick / derived + manual | per board derived ✓ |
| Google sign-in | window opened then closed flag / manual tick | flag ✓ |
| Cover letter / answers | template non-empty, ≥1 answer / manual ticks | derived ✓ |
| Edge/Chrome missing | warning notice only / leave out | warning ✓ |

## Help, regressions, README, packaging

| Question | Options | Selected |
|---|---|---|
| Help depth | numbered steps + links / plus screenshots / summary + provider link | numbered ✓ |
| Regressions | flip to ⚠ from watcher errors / configured only | ⚠ ✓ |
| README.txt | short 4-line / none | short ✓ |
| Packaging | build+zip script this phase / defer | this phase ✓ |

## Claude's Discretion

API shape for setup state, new settings flag names, requirements hash location, help wording and URLs, how Start.bat finds Python, redirect scope beyond `/`.

## Deferred Ideas

None.
