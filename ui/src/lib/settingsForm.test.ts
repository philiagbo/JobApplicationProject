import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { Settings } from '../api.ts'
import { addTag, formFrom, isDirty, payloadFrom, wholeNumberError } from './settingsForm.ts'

const server: Settings = {
  career_fields: ['Data Analyst'],
  known_skills: ['sql'],
  excluded_words: ['senior'],
  min_salary: 30000,
  location: 'London',
  watched_companies: ['NHS'], // not a form field: the picker saves it on its own
  reed_api_key: '••••ijkl',
  gmail_poll_minutes: 15,
  api_poll_minutes: 30,
  cover_letter_template: 'Hello',
}

test('formFrom returns the 7 form keys with numbers as text and the masked key kept', () => {
  const f = formFrom(server)
  assert.deepEqual(Object.keys(f).sort(), [
    'api_poll_minutes', 'career_fields', 'excluded_words', 'gmail_poll_minutes', 'location', 'min_salary', 'reed_api_key',
  ])
  assert.equal(f.min_salary, '30000')
  assert.equal(f.api_poll_minutes, '30')
  assert.equal(f.gmail_poll_minutes, '15')
  assert.equal(f.reed_api_key, '••••ijkl')
})

test('payloadFrom sends exactly the 7 keys with integer numbers', () => {
  const p = payloadFrom(formFrom(server))
  assert.deepEqual(Object.keys(p).sort(), [
    'api_poll_minutes', 'career_fields', 'excluded_words', 'gmail_poll_minutes', 'location', 'min_salary', 'reed_api_key',
  ])
  assert.equal(p.min_salary, 30000)
  assert.equal(p.api_poll_minutes, 30)
  assert.equal(p.gmail_poll_minutes, 15)
})

test('isDirty is false when identical, true after a location or tag change', () => {
  const saved = formFrom(server)
  assert.equal(isDirty(formFrom(server), saved), false)
  assert.equal(isDirty({ ...saved, location: 'Leeds' }, saved), true)
  assert.equal(isDirty({ ...saved, career_fields: [...saved.career_fields, 'Nurse'] }, saved), true)
})

test('wholeNumberError accepts 0 and rejects -1 for a minimum of 0', () => {
  assert.equal(wholeNumberError('0', 0), '')
  assert.equal(wholeNumberError('-1', 0), 'Enter a whole number, 0 or more.')
})

test('wholeNumberError accepts 1 and rejects 0 for a minimum of 1', () => {
  assert.equal(wholeNumberError('1', 1), '')
  assert.equal(wholeNumberError('0', 1), 'Enter a whole number, 1 or more.')
})

test('wholeNumberError rejects decimals, exponents and empty text without rounding', () => {
  for (const v of ['1.5', '2.0', '1e3', '', ' ']) assert.notEqual(wholeNumberError(v, 0), '', v)
})

test('a padded number is accepted and sent trimmed', () => {
  assert.equal(wholeNumberError(' 5 ', 1), '')
  assert.equal(payloadFrom({ ...formFrom(server), api_poll_minutes: ' 5 ' }).api_poll_minutes, 5)
})

test('wholeNumberError rejects numbers above MAX_SAFE_INTEGER', () => {
  assert.notEqual(wholeNumberError('9007199254740993', 0), '')
})

test('addTag trims and appends', () => {
  assert.deepEqual(addTag(['A'], '  Data Analyst '), ['A', 'Data Analyst'])
})

test('addTag ignores whitespace-only text', () => {
  const tags = ['A']
  assert.equal(addTag(tags, '   '), tags)
})

test('addTag ignores a case-insensitive duplicate', () => {
  const tags = ['Data Analyst']
  assert.equal(addTag(tags, 'data analyst'), tags)
})
