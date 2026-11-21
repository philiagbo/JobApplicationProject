import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { Job } from '../api.ts'
import { matches } from './filters.ts'

const job = (title: string, company = '') => ({ title, company }) as Job

test('no chips and an empty search match every job', () => {
  assert.equal(matches(job('Chef'), [], ''), true)
})

test('a chip matches the title case-insensitively', () => {
  assert.equal(matches(job('Data Analyst'), ['analyst'], ''), true)
})

test('several chips are OR', () => {
  const chips = ['nurse', 'analyst']
  assert.equal(matches(job('Night Nurse'), chips, ''), true)
  assert.equal(matches(job('Data Analyst'), chips, ''), true)
  assert.equal(matches(job('Chef'), chips, ''), false)
})

test('chips look at the title only, not the company', () => {
  assert.equal(matches(job('Chef', 'Acme'), ['acme'], ''), false)
})

test('search matches title or company as a substring', () => {
  assert.equal(matches(job('Chef', 'Acme'), [], 'ACM'), true)
  assert.equal(matches(job('Data Analyst'), [], 'analy'), true)
})

test('chips and search combine with AND', () => {
  const chips = ['analyst']
  assert.equal(matches(job('Data Analyst', 'Beta'), chips, 'beta'), true)
  assert.equal(matches(job('Data Analyst', 'Acme'), chips, 'beta'), false)
  assert.equal(matches(job('Chef', 'Beta'), chips, 'beta'), false)
})

test('sites are OR and combine with chips by AND', () => {
  const at = (title: string, source: string) => ({ title, company: '', source }) as Job
  assert.equal(matches(at('Data Analyst', 'reed'), [], '', []), true)
  assert.equal(matches(at('Data Analyst', 'reed'), [], '', ['reed', 'linkedin']), true)
  assert.equal(matches(at('Data Analyst', 'totaljobs'), [], '', ['reed', 'linkedin']), false)
  assert.equal(matches(at('Chef', 'reed'), ['analyst'], '', ['reed']), false)
})

test('a whitespace-only search applies no filter', () => {
  assert.equal(matches(job('Chef'), [], '   '), true)
})

test('matching is NFC-normalised but does not fold accents', () => {
  assert.equal(matches(job('Café Manager'), ['Café'], ''), true)
  assert.equal(matches(job('Café Manager'), ['Cafe'], ''), false)
})
