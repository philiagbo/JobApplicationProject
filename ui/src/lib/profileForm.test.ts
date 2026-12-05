import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { Profile } from '../api.ts'
import { detailsFrom } from './profileForm.ts'
import { isDirty } from './settingsForm.ts'

const server: Profile = { name: 'Jane Doe', email: 'jane@example.com', phone: '07700 900123', linkedin: '', skills: ['Excel'], cv_file: 'cv.pdf', cover_letter: '', cover_letter_default: 'Dear {company}' }

test('detailsFrom keeps the 5 profile fields and drops cv_file', () => {
  const d = detailsFrom(server)
  assert.deepEqual(Object.keys(d).sort(), ['email', 'linkedin', 'name', 'phone', 'skills'])
  assert.deepEqual(d, { name: 'Jane Doe', email: 'jane@example.com', phone: '07700 900123', linkedin: '', skills: ['Excel'] })
  assert.ok(!JSON.stringify(d).includes('cv_file'))
})

test('isDirty is false for identical details', () => {
  assert.equal(isDirty(detailsFrom(server), detailsFrom(server)), false)
})

test('isDirty is true after a name change or an added skill', () => {
  const saved = detailsFrom(server)
  assert.equal(isDirty({ ...saved, name: 'Janet Doe' }, saved), true)
  assert.equal(isDirty({ ...saved, skills: [...saved.skills, 'SQL'] }, saved), true)
})
