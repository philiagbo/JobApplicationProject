import { test } from 'node:test'
import assert from 'node:assert/strict'
import { connectedLine, splitPaste } from './adzuna.ts'

// Obviously fake values: 8 and 32 hex characters.
const ID = '0123abcd'
const KEY = '0123456789abcdef0123456789abcdef'

test('splitPaste finds both values in one paste, in any order', () => {
  assert.deepEqual(splitPaste(`${ID} ${KEY}`), { id: ID, key: KEY })
  assert.deepEqual(splitPaste(`${KEY}\n${ID}`), { id: ID, key: KEY })
  assert.deepEqual(splitPaste(`Application ID: ${ID}\nApplication Key: ${KEY}\n`), { id: ID, key: KEY })
})

test('splitPaste finds a single value', () => {
  assert.deepEqual(splitPaste(KEY), { key: KEY })
  assert.deepEqual(splitPaste(`  ${ID}  `), { id: ID })
})

test('splitPaste returns nothing for text that holds neither value', () => {
  assert.deepEqual(splitPaste(''), {})
  assert.deepEqual(splitPaste('hello there'), {})
  assert.deepEqual(splitPaste('0123abc'), {}) // 7 characters
  assert.deepEqual(splitPaste('0123456789abcdef0123456789abcde'), {}) // 31 characters
  assert.deepEqual(splitPaste('0123abcdz'), {}) // 8 hex then a letter that is not hex
  assert.deepEqual(splitPaste('0123456789abcdef0123456789abcdef0'), {}) // 33 characters is not an 8 plus a 32
})

test('splitPaste does not read 8 characters out of the middle of the key', () => {
  assert.deepEqual(splitPaste(KEY), { key: KEY })
})

const r = (jobs: number, field: string, location: string) => ({ jobs, field, location })

test('connectedLine names the count, field and place', () => {
  assert.equal(connectedLine(r(1204, 'Data Analyst', 'Leeds')), 'Adzuna connected. It has 1,204 Data Analyst jobs near Leeds right now.')
})

test('connectedLine leaves out the place when there is none', () => {
  assert.equal(connectedLine(r(12, 'Data Analyst', '')), 'Adzuna connected. It has 12 Data Analyst jobs right now.')
})

test('connectedLine uses the singular for one job', () => {
  assert.equal(connectedLine(r(1, 'Data Analyst', 'Leeds')), 'Adzuna connected. It has 1 Data Analyst job near Leeds right now.')
  assert.equal(connectedLine(r(0, 'Data Analyst', '')), 'Adzuna connected. It has 0 Data Analyst jobs right now.')
})

test('connectedLine asks for a career field when there is none', () => {
  assert.equal(connectedLine(r(50000, '', 'Leeds')), 'Adzuna connected. Add a career field to start finding jobs.')
})
