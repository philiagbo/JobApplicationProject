import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { Job } from '../api.ts'
import { actionLabel, arrange, choiceMode, displayQuestion, mergeQueue, metaLine, splitQueue, statusLine, timesAsked, toQueueJob } from './queue.ts'
import type { QueueJob } from './queue.ts'

const row = (id: number, status = 'queued', open = status !== 'queued'): QueueJob => ({ id, title: `T${id}`, company: 'Acme', location: '', url: `https://x.example/${id}`, source: id % 2 ? 'reed' : 'linkedin', status, reason: '', open })

test('statusLine words each status', () => {
  assert.deepEqual(statusLine('queued', ''), { word: 'Waiting', glyph: '', ok: false, reason: 'Not open. Click Continue applying to open it.' })
  assert.deepEqual(statusLine('filling', ''), { word: 'Filling in the form…', glyph: '', ok: false, reason: '' })
  assert.deepEqual(statusLine('ready', ''), { word: 'Ready to submit', glyph: '✓', ok: true, reason: 'Check it in the tab, then click Submit there.' })
})

test('statusLine shows the needs_input reason as-is, or none', () => {
  assert.deepEqual(statusLine('needs_input', 'Log in to continue'), { word: 'Needs your input', glyph: '!', ok: false, reason: 'Log in to continue' })
  assert.equal(statusLine('needs_input', '').reason, '')
})

test('statusLine falls back to Working for an unknown status', () => {
  assert.deepEqual(statusLine('weird', 'x'), { word: 'Working', glyph: '', ok: false, reason: '' })
})

test('splitQueue keeps server order in both groups', () => {
  const rows = [row(3, 'queued'), row(1, 'ready'), row(2, 'queued'), row(4, 'filling')]
  const { open, waiting } = splitQueue(rows)
  assert.deepEqual(open.map((r) => r.id), [1, 4])
  assert.deepEqual(waiting.map((r) => r.id), [3, 2])
})

test('arrange orders the queue, filters by site and leaves the input alone', () => {
  const rows = [row(1), row(2), row(3)]
  assert.deepEqual(arrange(rows, 'newest', []).map((r) => r.id), [3, 2, 1])
  assert.deepEqual(arrange(rows, 'oldest', []).map((r) => r.id), [1, 2, 3])
  assert.deepEqual(arrange(rows, 'newest', ['reed']).map((r) => r.id), [3, 1])
  assert.deepEqual(rows.map((r) => r.id), [1, 2, 3])
})

test('metaLine drops empty parts', () => {
  assert.equal(metaLine('Acme', 'London'), 'Acme · London')
  assert.equal(metaLine('Acme', ''), 'Acme')
  assert.equal(metaLine('', 'London'), 'London')
  assert.equal(metaLine('', ''), '')
})

test('actionLabel starts with the verb and drops " at " for an empty company', () => {
  assert.equal(actionLabel('Skip job', 'Nurse', 'NHS'), 'Skip job: Nurse at NHS')
  assert.equal(actionLabel('Skip job', 'Nurse', ''), 'Skip job: Nurse')
})

test('toQueueJob maps fill_reason to reason and derives open from status', () => {
  const job = { id: 7, title: 'Nurse', company: 'NHS', location: 'Leeds', url: 'https://x.example/7', source: 'reed', status: 'needs_input', fill_reason: 'Log in to continue' } as Job & { fill_reason: string }
  assert.deepEqual(toQueueJob(job), { id: 7, title: 'Nurse', company: 'NHS', location: 'Leeds', url: 'https://x.example/7', source: 'reed', status: 'needs_input', reason: 'Log in to continue', open: true })
  assert.deepEqual(toQueueJob({ ...job, status: 'queued', fill_reason: undefined }), { id: 7, title: 'Nurse', company: 'NHS', location: 'Leeds', url: 'https://x.example/7', source: 'reed', status: 'queued', reason: '', open: false })
})

test('mergeQueue drops hidden ids, replaces by override and appends missing overrides', () => {
  const rows = [row(1), row(2), row(3)]
  const over = { ...row(2), status: 'filling', open: true }
  const late = row(9, 'filling')
  const merged = mergeQueue(rows, new Set([1]), { 2: over, 9: late })
  assert.deepEqual(merged.map((r) => r.id), [2, 3, 9])
  assert.equal(merged[0], over)
  assert.deepEqual(mergeQueue(rows, new Set(), {}), rows)
})

test('mergeQueue never appends a hidden override', () => {
  assert.deepEqual(mergeQueue([], new Set([5]), { 5: row(5) }), [])
})

test('choiceMode: text for none, radios for 1 to 4, select for 5 or more', () => {
  assert.equal(choiceMode(null), 'text')
  assert.equal(choiceMode(undefined), 'text')
  assert.equal(choiceMode([]), 'text')
  assert.equal(choiceMode(['Yes']), 'radio')
  assert.equal(choiceMode(['a', 'b', 'c', 'd']), 'radio')
  assert.equal(choiceMode(['a', 'b', 'c', 'd', 'e']), 'select')
})

test('timesAsked says application once and applications otherwise', () => {
  assert.equal(timesAsked(1), 'Asked in 1 application')
  assert.equal(timesAsked(3), 'Asked in 3 applications')
})

test('displayQuestion capitalises the first letter and changes nothing else', () => {
  const q = (question: string) => ({ question, times_seen: 1, options: null })
  assert.equal(displayQuestion(q('do you need a visa?')), 'Do you need a visa?')
  assert.equal(displayQuestion(q('Already Fine')), 'Already Fine')
  assert.equal(displayQuestion(q('')), '')
})
