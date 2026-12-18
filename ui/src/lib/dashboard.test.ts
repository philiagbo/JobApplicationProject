import { test } from 'node:test'
import assert from 'node:assert/strict'
import { COUNTS, LABELS, avgDelta, avgText, deltaLine, isEmpty, oldestText, sourceRows } from './dashboard.ts'
import type { Metric, Stats, Week } from './dashboard.ts'

const m = (by_source: Record<string, number> = {}, total?: number): Metric => ({ total: total ?? Object.values(by_source).reduce((a, b) => a + b, 0), by_source })
const week = (found: Record<string, number> = {}, applied: Record<string, number> = {}, avg_score: number | null = null): Week => ({ found: m(found), queued: m(), applied: m(applied), dismissed: m(), avg_score })
const stats = (this_week: Week, last_week: Week, found_scores: Record<string, number> = {}): Stats =>
  ({ days: 7, this_week, last_week, found_scores, waiting: { strong: 0, strong_score: 90, queue: 0, queue_days: null } })

test('deltaLine words up, down and same', () => {
  assert.deepEqual(deltaLine(15, 12), { glyph: '↑', word: 'Up', text: '3 from 12 last week' })
  assert.deepEqual(deltaLine(3, 5), { glyph: '↓', word: 'Down', text: '2 from 5 last week' })
  assert.deepEqual(deltaLine(4, 0), { glyph: '↑', word: 'Up', text: '4 from 0 last week' })
  assert.deepEqual(deltaLine(0, 0), { glyph: '', word: '', text: 'Same as last week' })
})

test('avgText rounds half up and shows a dash for null', () => {
  assert.equal(avgText(72.5), '73')
  assert.equal(avgText(52), '52')
  assert.equal(avgText(null), '—')
})

test('avgDelta covers both, one and no weeks', () => {
  for (const [d, text] of [[avgDelta(null, null), 'No applications yet'], [avgDelta(60, null), 'Nothing applied last week'], [avgDelta(null, 53.4), 'Last week: 53']] as const) {
    assert.deepEqual(d, { glyph: '', word: '', text })
  }
  assert.deepEqual(avgDelta(72.5, 70), { glyph: '↑', word: 'Up', text: '3 from 70 last week' })
  const down = avgDelta(60, 65)
  assert.equal(down.glyph, '↓')
  assert.equal(down.text, '5 from 65 last week')
  assert.equal(avgDelta(70.4, 70.2).text, 'Same as last week')
})

test('sourceRows hides zero-in-both, sorts and scales', () => {
  const s = stats(week({ reed: 5, linkedin: 5, 'acme-jobs': 2, remotive: 0 }, { reed: 1, linkedin: 2 }), week({ indeed: 3 }), { reed: 77.4, linkedin: 0 })
  const { rows, max } = sourceRows(s)
  assert.deepEqual(rows.map((r) => [r.label, r.found, r.applied]), [['LinkedIn', 5, 2], ['Reed', 5, 1], ['Acme-jobs', 2, 0], ['Indeed', 0, 0]])
  assert.deepEqual(rows.map((r) => r.score), [0, 77.4, null, null]) // a real 0 is not "no jobs"
  assert.equal(max, 5)
  assert.deepEqual(sourceRows(stats(week(), week())), { rows: [], max: 1 })
})

test('oldestText words none, under a day, one and many', () => {
  assert.deepEqual([null, 0, 1, 22].map(oldestText), ['Nothing waiting', 'All added in the last day', 'Oldest added 1 day ago', 'Oldest added 22 days ago'])
})

test('isEmpty is true only when all four counts are 0 in both weeks', () => {
  assert.equal(isEmpty(stats(week({}, {}, 50), week())), true)
  const lastDismissed = stats(week(), { ...week(), dismissed: m({}, 1) })
  assert.equal(isEmpty(lastDismissed), false)
  assert.equal(isEmpty(stats({ ...week(), found: m({}, 1) }, week())), false)
})

test('COUNTS and LABELS name the four count tiles in order', () => {
  assert.deepEqual(COUNTS.map((k) => LABELS[k]), ['Jobs found', 'Added to queue', 'Applied', 'Dismissed'])
})
