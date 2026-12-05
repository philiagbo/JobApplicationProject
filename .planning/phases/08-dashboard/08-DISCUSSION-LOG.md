# Phase 8: Dashboard - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-05
**Phase:** 08-dashboard
**Areas discussed:** How counts are kept, What 'this week' means, Profile gaps scope, Layout and per-source view

All answers were the recommended option.

## How counts are kept
| Question | Options | Selected |
|---|---|---|
| Count storage | status_events log / current-status counts / per-status timestamp columns | status_events ✓ |
| Undo | removes event / counts every action | removes event ✓ |
| Backfill | one event per job from current status / start empty | backfill ✓ |

## What 'this week' means
| Question | Options | Selected |
|---|---|---|
| Week | rolling 7 vs 7 / calendar Mon–Sun | rolling ✓ |
| History | this vs last only / last 4 weeks bars | this vs last ✓ |
| Avg score period | same two windows / all time | same windows ✓ |

## Profile gaps scope
| Question | Options | Selected |
|---|---|---|
| Scope | all-time unanswered / same as queue box | all-time ✓ |
| Answer box | reuse QuestionsBox / new text-only | reuse ✓ |
| Count | top 5 + Show more / all | top 5 ✓ |

## Layout and per-source view
| Question | Options | Selected |
|---|---|---|
| Counts UI | stat tiles + delta line / paired bars | tiles ✓ |
| Per source | table with CSS bars / plain table | table + bars ✓ |
| Order | stats first / gaps first | stats first ✓ |
| Empty | zeros + "No jobs yet" link / single empty card | zeros + link ✓ |

## Claude's Discretion
API shape for stats and gaps, refresh cadence, wording, lib split, whether skipped is shown.

## Deferred Ideas
None.
