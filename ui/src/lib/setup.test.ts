import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { SetupState, SetupStepState, StepId } from '../api.ts'
import { allDone, badgeCount, firstOpenId, introText, needsSetup, progressLine, rowView } from './setup.ts'

const ORDER: StepId[] = ['cv', 'look', 'reed', 'adzuna', 'gmail', 'alerts', 'signin', 'cover', 'answers']
const REQUIRED: StepId[] = ['cv', 'look', 'gmail'] // what the API marks required
const MISSING: Record<string, string[]> = { cv: ['cv', 'name', 'email'], look: ['career_fields', 'location'] }

function state(over: Partial<Record<StepId, Partial<SetupStepState>>> = {}, top: Partial<SetupState> = {}): SetupState {
  const steps = ORDER.map((id): SetupStepState => ({
    id,
    required: REQUIRED.includes(id),
    done: false,
    ...(MISSING[id] ? { missing: MISSING[id] } : {}),
    ...(id === 'alerts' ? { boards: { indeed: false, linkedin: false, 'cv-library': false, totaljobs: false } } : {}),
    ...over[id],
  }))
  return { skipped: false, browser_found: true, gmail_address: '', steps, ...top }
}
const requiredDone = () => state({ cv: { done: true, missing: [] }, look: { done: true, missing: [] }, reed: { done: true }, gmail: { done: true } }, { gmail_address: 'me@gmail.com' })
const step = (s: SetupState, id: StepId) => s.steps.find((x) => x.id === id)!
const view = (s: SetupState, id: StepId) => rowView(step(s, id), s)

test('needsSetup is true on a fresh state', () => assert.equal(needsSetup(state()), true))
test('needsSetup is false when skipped', () => assert.equal(needsSetup(state({}, { skipped: true })), false))
test('needsSetup is false when only optional steps are open', () => assert.equal(needsSetup(requiredDone()), false))
test('needsSetup ignores a warning on a done required step', () => {
  const s = state({ cv: { done: true }, look: { done: true }, reed: { done: true, warning: true }, gmail: { done: true } })
  assert.equal(needsSetup(s), false)
})

test('badgeCount counts not-done steps plus warnings', () => {
  assert.equal(badgeCount(state()), 9)
  const s = state({ cv: { done: true }, look: { done: true }, reed: { done: true, warning: true }, gmail: { done: true } })
  assert.equal(badgeCount(s), 6)
})

test('rowView cv wording and targets', () => {
  const s = state()
  assert.deepEqual(view(s, 'cv'), { title: 'Your CV and details', glyph: '○', prefix: 'Not done: ', status: 'Still needed: CV, name, email address', to: '/profile#your-cv', strong: true })
  const email = state({ cv: { missing: ['email'] } })
  assert.equal(view(email, 'cv').status, 'Email address missing')
  assert.equal(view(email, 'cv').to, '/profile#profile-email')
  assert.equal(view(state({ cv: { missing: ['cv'] } }), 'cv').status, 'CV missing')
  assert.equal(view(state({ cv: { missing: ['cv', 'email'] } }), 'cv').status, 'Still needed: CV, email address')
  assert.equal(view(state({ cv: { missing: ['name'] } }), 'cv').to, '/profile#profile-name')
  const done = view(state({ cv: { done: true, missing: [] } }), 'cv')
  assert.deepEqual([done.glyph, done.prefix, done.status, done.strong], ['✓', 'Done: ', 'CV uploaded and details saved', false])
})

test('rowView look wording and targets', () => {
  assert.equal(view(state(), 'look').status, 'Career fields and location missing')
  assert.equal(view(state(), 'look').to, '/settings#career-fields')
  const loc = view(state({ look: { missing: ['location'] } }), 'look')
  assert.deepEqual([loc.status, loc.to], ['Location missing', '/settings#location'])
  assert.equal(view(state({ look: { missing: ['career_fields'] } }), 'look').status, 'Career fields missing')
  assert.equal(view(state({ look: { done: true, missing: [] } }), 'look').status, 'Career fields and location set')
})

test('rowView reed and gmail states', () => {
  assert.equal(view(state(), 'reed').status, 'Reed key missing')
  assert.equal(view(state(), 'reed').to, '/settings#reed-key')
  assert.equal(view(state({ reed: { done: true } }), 'reed').status, 'Reed key saved')
  const warn = view(state({ reed: { done: true, warning: true } }), 'reed')
  assert.deepEqual([warn.glyph, warn.prefix, warn.status, warn.strong], ['⚠', 'Needs attention: ', 'Reed rejected the key: check it', true])
  assert.equal(view(state(), 'gmail').status, 'Gmail not connected')
  assert.equal(view(state({ gmail: { done: true } }, { gmail_address: 'me@gmail.com' }), 'gmail').status, 'Connected as me@gmail.com')
  const gw = view(state({ gmail: { done: true, warning: true } }, { gmail_address: 'me@gmail.com' }), 'gmail')
  assert.deepEqual([gw.glyph, gw.status, gw.to], ['⚠', 'Gmail login failed: reconnect', '/settings#gmail'])
})

test('rowView adzuna states', () => {
  assert.deepEqual([view(state(), 'adzuna').title, view(state(), 'adzuna').status, view(state(), 'adzuna').to], ['Connect Adzuna', 'Adzuna not connected', '/settings#adzuna'])
  assert.equal(view(state({ adzuna: { done: true } }), 'adzuna').status, 'Adzuna connected')
  const warn = view(state({ adzuna: { done: true, warning: true } }), 'adzuna')
  assert.deepEqual([warn.glyph, warn.prefix, warn.status, warn.strong], ['⚠', 'Needs attention: ', 'Adzuna rejected the keys: check them', true])
})

test('rowView alerts status', () => {
  assert.equal(view(state(), 'alerts').status, 'Connect Gmail first (step 5)')
  assert.equal(view(state({}, { gmail_address: 'me@gmail.com' }), 'alerts').status, 'Waiting for the first alert email')
  // keys in the sorted order Flask sends them: the line still follows the fixed board order
  const boards = { 'cv-library': false, indeed: false, linkedin: true, totaljobs: true }
  const v = view(state({ alerts: { done: true, boards } }, { gmail_address: 'me@gmail.com' }), 'alerts')
  assert.equal(v.status, 'LinkedIn ✓ · Indeed ○ · CV-Library ○ · Totaljobs ✓')
  assert.equal(v.to, '/settings#gmail')
})

test('rowView the optional steps', () => {
  assert.deepEqual([view(state(), 'signin').title, view(state(), 'signin').status, view(state(), 'signin').to], ['Sign in to Google once', 'Not done yet', '/settings#google-signin'])
  assert.equal(view(state({ signin: { done: true } }), 'signin').status, 'Done')
  assert.deepEqual([view(state(), 'cover').status, view(state(), 'cover').to], ['Using the standard letter', '/profile#cover-letter'])
  assert.equal(view(state({ cover: { done: true } }), 'cover').status, 'Your cover letter is saved')
  assert.deepEqual([view(state(), 'answers').status, view(state(), 'answers').to], ['No saved answers yet', '/profile#saved-answers'])
  assert.equal(view(state({ answers: { done: true } }), 'answers').status, 'You have saved answers')
})

test('firstOpenId is the first not-done step', () => assert.equal(firstOpenId(state()), 'cv'))
test('firstOpenId skips done and warning steps', () => {
  const s = state({ cv: { done: true }, look: { done: true }, reed: { done: true, warning: true } })
  assert.equal(firstOpenId(s), 'adzuna')
  assert.equal(firstOpenId(state({ cv: { done: true }, look: { done: true }, reed: { done: true }, adzuna: { done: true, warning: true } })), 'gmail')
})
test('firstOpenId is null when every step is done', () => {
  const s = state(Object.fromEntries(ORDER.map((id) => [id, { done: true }])))
  assert.equal(firstOpenId(s), null)
})

test('progressLine counts done and required steps left', () => {
  assert.equal(progressLine(state()), '0 of 9 steps done. 3 required steps left.')
  const one = state({ cv: { done: true }, look: { done: true }, reed: { done: true }, signin: { done: true }, cover: { done: true }, answers: { done: true }, alerts: { done: true } })
  assert.equal(progressLine(one), '7 of 9 steps done. 1 required step left.')
  assert.equal(progressLine(state(Object.fromEntries(ORDER.map((id) => [id, { done: true }])))), '9 of 9 steps done. All required steps are done.')
})

const INTRO = 'Job Helper needs a few things before it can find jobs and fill in applications for you.'
const TAIL = 'You can come back here any time from the Setup link.'
test('introText gives the full intro while a required step is open', () => {
  assert.equal(introText(state()), `${INTRO} Steps 1, 2 and 5 are needed. The rest are optional but help a lot. ${TAIL}`)
})
test('introText swaps the middle once the required steps are done', () => {
  assert.equal(introText(requiredDone()), `${INTRO} The needed steps are done. The rest are optional but help a lot. ${TAIL}`)
})

test('allDone is true only when every step is done and none warns', () => {
  const all = Object.fromEntries(ORDER.map((id) => [id, { done: true }]))
  assert.equal(allDone(state(all)), true)
  assert.equal(allDone(state({ ...all, reed: { done: true, warning: true } })), false)
  assert.equal(allDone(state()), false)
})
