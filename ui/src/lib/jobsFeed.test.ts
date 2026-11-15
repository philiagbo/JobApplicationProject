import { test } from 'node:test'
import assert from 'node:assert/strict'
import { acceptNew, applyPoll, badgeText, byScore, emptyFeed, hide, mergeByScore, nextFocusId, put, tabTitle, total } from './jobsFeed.ts'
import type { Job } from '../api.ts'

const job = (id: number, score: number, over: Partial<Job> = {}) =>
  ({ id, score, title: `Job ${id}`, company: 'Acme', ...over }) as Job
const ids = (jobs: Job[]) => jobs.map((j) => j.id)

test('first poll shows everything sorted by score and counts it all as seen', () => {
  const f = applyPoll(emptyFeed, [job(1, 50), job(2, 90), job(3, 70)])
  assert.equal(f.loaded, true)
  assert.deepEqual(ids(f.shown), [2, 3, 1])
  assert.deepEqual([...f.seen].sort(), [1, 2, 3])
  assert.deepEqual(f.pending, [])
})

test('equal scores sort newest id first, and sorting twice gives the same order', () => {
  const list = [job(1, 80), job(3, 80), job(2, 80)]
  const once = [...list].sort(byScore)
  assert.deepEqual(ids(once), [3, 2, 1])
  assert.deepEqual(ids([...once].sort(byScore)), ids(once))
})

test('a later poll puts an unseen id in pending and leaves shown alone', () => {
  const f1 = applyPoll(emptyFeed, [job(1, 50)])
  const f2 = applyPoll(f1, [job(1, 50), job(2, 99)])
  assert.deepEqual(ids(f2.shown), [1])
  assert.deepEqual(ids(f2.pending), [2])
})

test('acceptNew merges pending into shown by score and marks it seen', () => {
  const f = acceptNew(applyPoll(applyPoll(emptyFeed, [job(1, 50)]), [job(1, 50), job(2, 99)]))
  assert.deepEqual(ids(f.shown), [2, 1])
  assert.deepEqual(f.pending, [])
  assert.ok(f.seen.has(2))
})

test('a job missing from a later poll leaves shown and pending at once', () => {
  const f1 = applyPoll(applyPoll(emptyFeed, [job(1, 50), job(2, 40)]), [job(1, 50), job(2, 40), job(3, 10)])
  const f2 = applyPoll(f1, [job(2, 40)])
  assert.deepEqual(ids(f2.shown), [2])
  assert.deepEqual(f2.pending, [])
})

test('hide removes a job and an in-flight poll cannot bring it back or count it as new', () => {
  const f1 = hide(applyPoll(emptyFeed, [job(1, 50), job(2, 40)]), 1)
  assert.deepEqual(ids(f1.shown), [2])
  const f2 = applyPoll(f1, [job(1, 50), job(2, 40)])
  assert.deepEqual(ids(f2.shown), [2])
  assert.deepEqual(f2.pending, [])
})

test('put after hide restores the job at its score position and it never counts as new', () => {
  const f1 = hide(applyPoll(emptyFeed, [job(1, 90), job(2, 50), job(3, 10)]), 2)
  const f2 = put(f1, job(2, 50))
  assert.deepEqual(ids(f2.shown), [1, 2, 3])
  assert.equal(f2.removed.has(2), false)
  assert.ok(f2.seen.has(2))
  assert.deepEqual(applyPoll(f2, [job(1, 90), job(2, 50), job(3, 10)]).pending, [])
})

test('put with a changed score moves the job and replaces the stale object', () => {
  const f1 = applyPoll(emptyFeed, [job(1, 90), job(2, 50)])
  const f2 = put(f1, job(2, 95, { title: 'Re-scored' }))
  assert.deepEqual(ids(f2.shown), [2, 1])
  assert.equal(f2.shown[0].title, 'Re-scored')
})

test('two jobs with the same title and company but different ids both stay', () => {
  const same = { title: 'Nurse', company: 'NHS' }
  const f = applyPoll(emptyFeed, [job(1, 60, same), job(2, 60, same)])
  assert.deepEqual(ids(f.shown), [2, 1])
  assert.deepEqual(ids(mergeByScore(f.shown, [job(3, 60, same)])), [3, 2, 1])
})

test('an empty first poll is loaded with nothing shown', () => {
  const f = applyPoll(emptyFeed, [])
  assert.equal(f.loaded, true)
  assert.deepEqual(f.shown, [])
  assert.equal(total(f), 0)
})

test('total counts shown plus pending', () => {
  const f = applyPoll(applyPoll(emptyFeed, [job(1, 50), job(2, 40)]), [job(1, 50), job(2, 40), job(3, 30)])
  assert.equal(total(f), 3)
})

test('badgeText is empty at zero and caps at 99+', () => {
  assert.equal(badgeText(0), '')
  assert.equal(badgeText(1), '1')
  assert.equal(badgeText(99), '99')
  assert.equal(badgeText(100), '99+')
})

test('tabTitle adds the unread count only above zero', () => {
  assert.equal(tabTitle('Jobs', 0), 'Jobs · Job Helper')
  assert.equal(tabTitle('Settings', 3), '(3) Settings · Job Helper')
})

test('nextFocusId picks the next, else the previous, else null', () => {
  assert.equal(nextFocusId([1, 2, 3], 2), 3)
  assert.equal(nextFocusId([1, 2, 3], 3), 2)
  assert.equal(nextFocusId([7], 7), null)
})

test('no reducer mutates the feed it is given', () => {
  const f = applyPoll(applyPoll(emptyFeed, [job(1, 50), job(2, 40)]), [job(1, 50), job(2, 40), job(3, 30)])
  const snap = JSON.stringify({ ...f, seen: [...f.seen], removed: [...f.removed] })
  applyPoll(f, [job(9, 1)])
  acceptNew(f)
  hide(f, 1)
  put(f, job(5, 5))
  assert.equal(JSON.stringify({ ...f, seen: [...f.seen], removed: [...f.removed] }), snap)
})
