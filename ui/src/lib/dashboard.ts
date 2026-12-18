import { sourceLabel } from './jobText.ts'

export type Metric = { total: number; by_source: Record<string, number> }
export type Week = { found: Metric; queued: Metric; applied: Metric; dismissed: Metric; avg_score: number | null }
export type Waiting = { strong: number; strong_score: number; queue: number; queue_days: number | null }
export type Stats = { days: number; this_week: Week; last_week: Week; found_scores: Record<string, number>; waiting: Waiting }
export type Delta = { glyph: '' | '↑' | '↓'; word: '' | 'Up' | 'Down'; text: string }
export type SourceRow = { source: string; label: string; found: number; score: number | null; applied: number }

export const COUNTS = ['found', 'queued', 'applied', 'dismissed'] as const
export const LABELS: Record<(typeof COUNTS)[number], string> = { found: 'Jobs found', queued: 'Added to queue', applied: 'Applied', dismissed: 'Dismissed' }

// The glyph is aria-hidden and the word visually hidden, so the line is heard as "Up 3 from 12 last week".
// Direction is words and arrows, never colour (D-10).
export function deltaLine(now: number, before: number): Delta {
  if (now === before) return { glyph: '', word: '', text: 'Same as last week' }
  const up = now > before
  return { glyph: up ? '↑' : '↓', word: up ? 'Up' : 'Down', text: `${Math.abs(now - before)} from ${before} last week` }
}

// queue_days counts whole 24-hour days, so 0 can still be yesterday: never say "today".
export function oldestText(days: number | null): string {
  if (days === null) return 'Nothing waiting'
  if (days < 1) return 'All added in the last day'
  return `Oldest added ${days} ${days === 1 ? 'day' : 'days'} ago`
}

// avg_score arrives raw from the API; rounding is done here only (D-06).
export const avgText = (n: number | null) => (n === null ? '—' : String(Math.round(n)))

export function avgDelta(now: number | null, before: number | null): Delta {
  const none = (text: string): Delta => ({ glyph: '', word: '', text })
  if (now === null && before === null) return none('No applications yet')
  if (before === null) return none('Nothing applied last week')
  if (now === null) return none(`Last week: ${Math.round(before)}`)
  return deltaLine(Math.round(now), Math.round(before))
}

// D-11: only sources at 0 in found and applied in both weeks are hidden; bars scale to the biggest found.
export function sourceRows(s: Stats): { rows: SourceRow[]; max: number } {
  const weeks = [s.this_week, s.last_week]
  const names = new Set(weeks.flatMap((w) => [w.found, w.applied].flatMap((m) => Object.keys(m.by_source).filter((k) => m.by_source[k] > 0))))
  const rows = [...names]
    .map((source) => ({ source, label: sourceLabel(source), found: s.this_week.found.by_source[source] ?? 0, score: s.found_scores[source] ?? null, applied: s.this_week.applied.by_source[source] ?? 0 }))
    .sort((a, b) => b.found - a.found || b.applied - a.applied || a.label.localeCompare(b.label))
  return { rows, max: Math.max(1, ...rows.map((r) => r.found)) }
}

// D-13/D-14: the page only knows two weeks, so empty means all four counts are 0 in both.
export const isEmpty = (s: Stats) => COUNTS.every((k) => s.this_week[k].total === 0 && s.last_week[k].total === 0)
