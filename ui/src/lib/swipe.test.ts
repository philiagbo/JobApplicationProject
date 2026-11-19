import { test } from 'node:test'
import assert from 'node:assert/strict'
import { actionForKey, decideSwipe, pickTop, type KeyInfo } from './swipe.ts'

const jobs = [{ id: 3 }, { id: 2 }, { id: 1 }]
const none = new Set<number>()

test('pickTop returns the first job when nothing is leaving or pinned', () => {
  assert.equal(pickTop(jobs, none, null)?.id, 3)
})

test('pickTop skips leaving jobs and returns the first that is not', () => {
  assert.equal(pickTop(jobs, new Set([3]), null)?.id, 2)
  assert.equal(pickTop(jobs, new Set([3, 2]), null)?.id, 1)
})

test('pickTop returns the pinned job even when it is not first', () => {
  assert.equal(pickTop(jobs, none, 1)?.id, 1)
})

test('pickTop ignores a pinned id that is missing or leaving', () => {
  assert.equal(pickTop(jobs, none, 99)?.id, 3)
  assert.equal(pickTop(jobs, new Set([1]), 1)?.id, 3)
})

test('pickTop returns null for an empty list and when every job is leaving', () => {
  assert.equal(pickTop([], none, null), null)
  assert.equal(pickTop(jobs, new Set([1, 2, 3]), null), null)
})

const key = (over: Partial<KeyInfo>): KeyInfo => ({
  key: 'ArrowRight', altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, repeat: false, defaultPrevented: false, typing: false, ...over,
})

test('actionForKey maps ArrowLeft to dismiss and ArrowRight to queue', () => {
  assert.equal(actionForKey(key({ key: 'ArrowLeft' })), 'dismiss')
  assert.equal(actionForKey(key({ key: 'ArrowRight' })), 'queue')
})

test('actionForKey ignores every other key', () => {
  for (const k of ['ArrowUp', 'ArrowDown', 'Enter', ' ', 'a', 'Escape']) assert.equal(actionForKey(key({ key: k })), null)
})

test('actionForKey ignores an arrow with any modifier held', () => {
  for (const m of ['altKey', 'ctrlKey', 'metaKey', 'shiftKey'] as const) {
    assert.equal(actionForKey(key({ key: 'ArrowLeft', [m]: true })), null)
    assert.equal(actionForKey(key({ key: 'ArrowRight', [m]: true })), null)
  }
})

test('actionForKey ignores key repeat', () => {
  assert.equal(actionForKey(key({ repeat: true })), null)
})

test('actionForKey ignores keys pressed while typing', () => {
  assert.equal(actionForKey(key({ typing: true })), null)
})

test('actionForKey ignores an already-handled event', () => {
  assert.equal(actionForKey(key({ defaultPrevented: true })), null)
})

test('decideSwipe: a far drag queues right and dismisses left', () => {
  assert.equal(decideSwipe(200, 0, 600), 'queue')
  assert.equal(decideSwipe(-200, 0, 600), 'dismiss')
})

test('decideSwipe: a short, slow drag is null', () => {
  assert.equal(decideSwipe(30, 100, 600), null)
})

test('decideSwipe: no offset is null even when fast', () => {
  assert.equal(decideSwipe(0, 900, 600), null)
})

test('decideSwipe: a flick in the offset direction counts', () => {
  assert.equal(decideSwipe(60, 800, 600), 'queue')
  assert.equal(decideSwipe(-60, -800, 600), 'dismiss')
})

test('decideSwipe: a flick shorter than FLICK_MIN_PX is null', () => {
  assert.equal(decideSwipe(30, 900, 600), null)
})

test('decideSwipe: a flick against the offset is null', () => {
  assert.equal(decideSwipe(80, -900, 600), null)
})

test('decideSwipe: the far threshold is exactly 120 at width 600', () => {
  assert.equal(decideSwipe(120, 0, 600), 'queue')
  assert.equal(decideSwipe(119, 0, 600), null)
})

test('decideSwipe: a narrow card uses 40% of its width (115.2 at 288)', () => {
  assert.equal(decideSwipe(116, 0, 288), 'queue')
  assert.equal(decideSwipe(115, 0, 288), null)
})
