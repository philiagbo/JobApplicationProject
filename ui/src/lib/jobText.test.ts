import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { Job } from '../api.ts'
import { countLine, experienceText, metaLine, safeHref, sourceLabel } from './jobText.ts'

const job = (company: string, location: string, salary: string, salary_text = '') =>
  ({ company, location, salary, summary: { salary_text } }) as Job

test('sourceLabel maps the known sources', () => {
  assert.deepEqual(
    ['reed', 'adzuna', 'remotive', 'linkedin', 'indeed', 'cv-library', 'totaljobs'].map(sourceLabel),
    ['Reed', 'Adzuna', 'Remotive', 'LinkedIn', 'Indeed', 'CV-Library', 'Totaljobs'],
  )
})

test('sourceLabel capitalises unknown sources and keeps empty empty', () => {
  assert.equal(sourceLabel('monster'), 'Monster')
  assert.equal(sourceLabel(''), '')
})

test('metaLine joins company, location and salary and omits empty parts', () => {
  assert.equal(metaLine(job('Acme', 'London', '£40,000')), 'Acme · London · £40,000')
  assert.equal(metaLine(job('', 'London', '£40,000')), 'London · £40,000')
  assert.equal(metaLine(job('Acme', '', '£40,000')), 'Acme · £40,000')
})

test('metaLine falls back to the parsed salary, then to Salary not listed', () => {
  assert.equal(metaLine(job('Acme', 'London', '', '£50k')), 'Acme · London · £50k')
  assert.equal(metaLine(job('Acme', 'London', '')), 'Acme · London · Salary not listed')
})

test('experienceText pluralises', () => {
  assert.equal(experienceText(1), '1 year')
  assert.equal(experienceText(3), '3 years')
})

test('safeHref allows only http and https', () => {
  assert.equal(safeHref('https://x.co/1'), 'https://x.co/1')
  assert.equal(safeHref('http://x.co/1'), 'http://x.co/1')
  for (const bad of ['javascript:alert(1)', 'JAVASCRIPT:alert(1)', ' https://x.co', '']) assert.equal(safeHref(bad), null)
})

test('countLine says how many jobs show', () => {
  assert.equal(countLine(5, 5), '5 jobs')
  assert.equal(countLine(1, 1), '1 job')
  assert.equal(countLine(3, 10), 'Showing 3 of 10 jobs')
})
