import { test } from 'node:test'
import assert from 'node:assert/strict'
import { NetworkError, errorText, messageFor } from './errors.ts'

test('errorText shows the API error as-is', () => {
  assert.equal(errorText(404, { error: 'Job not found' }), 'Job not found')
})

test('errorText falls back to the status when there is no body', () => {
  assert.equal(errorText(500, null), 'Request failed (500)')
})

test('errorText ignores a non-string or empty error', () => {
  assert.equal(errorText(400, { error: 5 }), 'Request failed (400)')
  assert.equal(errorText(400, { error: '' }), 'Request failed (400)')
})

test('messageFor gives the caller fallback for a network error', () => {
  const fallback = 'Could not load jobs. Is the app still running?'
  assert.equal(messageFor(new NetworkError(), fallback), fallback)
})

test('messageFor keeps an API error message, and falls back for anything else', () => {
  assert.equal(messageFor(new Error('Fetch already running'), 'x'), 'Fetch already running')
  assert.equal(messageFor('weird', 'x'), 'x')
})
