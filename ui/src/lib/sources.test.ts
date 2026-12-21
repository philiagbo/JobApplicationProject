import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { SourceEntry } from '../api.ts'
import { checkLines, relativeTime, sourceRow } from './sources.ts'

test('checkLines lists non-zero sources with counts', () => {
  assert.deepEqual(checkLines({ new: 4, by_source: { reed: 3, remotive: 1 }, errors: {} }), ['Check finished. 4 new jobs found (Reed 3, Remotive 1).'])
})

test('checkLines omits zero counts', () => {
  assert.deepEqual(checkLines({ new: 3, by_source: { reed: 0, remotive: 3 }, errors: {} }), ['Check finished. 3 new jobs found (Remotive 3).'])
})

test('checkLines says when nothing is new', () => {
  assert.deepEqual(checkLines({ new: 0, by_source: {}, errors: {} }), ['Check finished. No new jobs found.'])
})

test('checkLines uses the singular for one job', () => {
  assert.deepEqual(checkLines({ new: 1, by_source: { gmail: 1 }, errors: {} }), ['Check finished. 1 new job found (Gmail alerts 1).'])
})

test('checkLines adds a line per failed source', () => {
  assert.deepEqual(checkLines({ new: 2, by_source: { remotive: 2 }, errors: { reed: 'Reed rejected the API key' } }), [
    'Check finished. 2 new jobs found (Remotive 2).',
    '! Reed: Reed rejected the API key',
  ])
})

const NOW = Date.parse('2026-11-15T12:00:00Z')
const ago = (seconds: number) => new Date(NOW - seconds * 1000).toISOString()
const opts = { hasReedKey: true, adzunaConnected: true, gmailConnected: true }
const okEntry: SourceEntry = { last_poll: ago(300), ok: true, last_ok_at: ago(300), error: null, new: 0 }

test('relativeTime under a minute is just now', () => {
  assert.equal(relativeTime(ago(59), NOW), 'just now')
})

test('relativeTime minutes', () => {
  assert.equal(relativeTime(ago(60), NOW), '1 minute ago')
  assert.equal(relativeTime(ago(300), NOW), '5 minutes ago')
})

test('relativeTime hour boundary', () => {
  assert.equal(relativeTime(ago(3599), NOW), '59 minutes ago')
  assert.equal(relativeTime(ago(3600), NOW), '1 hour ago')
})

test('relativeTime hours and days', () => {
  assert.equal(relativeTime(ago(23 * 3600), NOW), '23 hours ago')
  assert.equal(relativeTime(ago(24 * 3600), NOW), '1 day ago')
  assert.equal(relativeTime(ago(3 * 86400), NOW), '3 days ago')
})

test('relativeTime future is just now, junk is empty', () => {
  assert.equal(relativeTime(ago(-500), NOW), 'just now')
  assert.equal(relativeTime('not a date', NOW), '')
})

test('sourceRow: Reed without a key', () => {
  assert.equal(sourceRow('reed', undefined, { ...opts, hasReedKey: false }, NOW).status, 'Needs an API key (add one above)')
})

test('sourceRow: Gmail not connected wins over any entry', () => {
  assert.equal(sourceRow('gmail', okEntry, { ...opts, gmailConnected: false }, NOW).status, 'Not connected')
})

test('sourceRow: Adzuna not connected wins over any entry', () => {
  assert.equal(sourceRow('adzuna', okEntry, { ...opts, adzunaConnected: false }, NOW).status, 'Not connected')
})

test('sourceRow: Adzuna connected but not checked since the app started', () => {
  assert.equal(sourceRow('adzuna', undefined, opts, NOW).status, 'Connected. Checked about twice a day.')
  assert.equal(sourceRow('adzuna', okEntry, opts, NOW).status, 'Working')
})

test('checkLines names Adzuna', () => {
  assert.deepEqual(checkLines({ new: 2, by_source: { adzuna: 2 }, errors: {} }), ['Check finished. 2 new jobs found (Adzuna 2).'])
})

test('sourceRow: no entry yet', () => {
  const r = sourceRow('remotive', undefined, opts, NOW)
  assert.equal(r.status, 'Not checked yet')
  assert.equal(r.when, '')
})

test('sourceRow: ok entry', () => {
  const r = sourceRow('remotive', okEntry, opts, NOW)
  assert.deepEqual([r.status, r.glyph, r.when, r.note, r.whenIso], ['Working', '✓', 'Last checked 5 minutes ago', '', okEntry.last_poll])
})

test('sourceRow: ok with a warning becomes a note', () => {
  const r = sourceRow('reed', { ...okEntry, error: 'Reed returned 3 malformed jobs' }, opts, NOW)
  assert.equal(r.note, 'Note: Reed returned 3 malformed jobs')
  assert.equal(r.error, '')
})

test('sourceRow: failed entry', () => {
  const never = sourceRow('reed', { last_poll: ago(5), ok: false, last_ok_at: null, error: 'boom' }, opts, NOW)
  assert.deepEqual([never.status, never.glyph, never.error, never.when], ['Problem', '!', 'boom', 'Has not worked yet'])
  const before = sourceRow('reed', { last_poll: ago(5), ok: false, last_ok_at: ago(7200), error: 'boom' }, opts, NOW)
  assert.equal(before.when, 'Last worked 2 hours ago')
  assert.equal(before.whenIso, ago(7200))
})

test('sourceRow: found line', () => {
  assert.equal(sourceRow('reed', { ...okEntry, new: 3 }, opts, NOW).found, 'Found 3 new jobs last time.')
  assert.equal(sourceRow('reed', { ...okEntry, new: 1 }, opts, NOW).found, 'Found 1 new job last time.')
  assert.equal(sourceRow('reed', { ...okEntry, new: 0 }, opts, NOW).found, '')
  assert.equal(sourceRow('reed', { last_poll: ago(5), ok: true, last_ok_at: ago(5), error: null }, opts, NOW).found, '')
})
