import { test } from 'node:test'
import assert from 'node:assert/strict'
import { VIEW_KEY, parseView, readView, saveView } from './viewPref.ts'

test('parseView keeps swipe and list', () => {
  assert.equal(parseView('swipe'), 'swipe')
  assert.equal(parseView('list'), 'list')
})

test('parseView falls back to swipe for anything else', () => {
  for (const raw of [null, '', 'grid', 'SWIPE', ' list', 'list ']) assert.equal(parseView(raw), 'swipe')
})

test('readView reads exactly the jobhelper.view key', () => {
  const asked: string[] = []
  const store = () => ({ getItem: (k: string) => (asked.push(k), 'list') })
  assert.equal(VIEW_KEY, 'jobhelper.view')
  assert.equal(readView(store), 'list')
  assert.deepEqual(asked, ['jobhelper.view'])
})

test('readView returns swipe when the store or getItem throws', () => {
  assert.equal(readView(() => { throw new Error('blocked') }), 'swipe')
  assert.equal(readView(() => ({ getItem: () => { throw new Error('blocked') } })), 'swipe')
})

test('saveView writes the value under VIEW_KEY', () => {
  const wrote: [string, string][] = []
  saveView(() => ({ setItem: (k: string, v: string) => void wrote.push([k, v]) }), 'list')
  assert.deepEqual(wrote, [['jobhelper.view', 'list']])
})

test('saveView does not throw when the store or setItem throws', () => {
  assert.doesNotThrow(() => saveView(() => { throw new Error('blocked') }, 'list'))
  assert.doesNotThrow(() => saveView(() => ({ setItem: () => { throw new Error('full') } }), 'swipe'))
})
