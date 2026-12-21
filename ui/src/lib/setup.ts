import type { SetupState, SetupStepState, StepId } from '../api.ts'

export const STEP_TITLES: Record<StepId, string> = {
  cv: 'Your CV and details',
  look: 'What jobs to look for',
  reed: 'Reed API key',
  adzuna: 'Connect Adzuna',
  gmail: 'Connect Gmail',
  alerts: 'Job alert emails',
  signin: 'Sign in to Google once',
  cover: 'Cover letter',
  answers: 'Saved answers',
}

// Fixed order: the API's board keys arrive sorted, not in this order.
export const BOARD_NAMES: [string, string][] = [
  ['linkedin', 'LinkedIn'],
  ['indeed', 'Indeed'],
  ['cv-library', 'CV-Library'],
  ['totaljobs', 'Totaljobs'],
]

// A warning step is still done, so it never sends the person back to Setup.
export const needsSetup = (s: SetupState) => !s.skipped && s.steps.some((st) => st.required && !st.done)

export const badgeCount = (s: SetupState) => s.steps.filter((st) => !st.done || st.warning).length

const CV_LABELS: Record<string, string> = { cv: 'CV', name: 'name', email: 'email address' }
const cap = (t: string) => t.charAt(0).toUpperCase() + t.slice(1)
const CV_FIELD_ID: Record<string, string> = { name: '#profile-name', email: '#profile-email' }

export type RowView = { title: string; glyph: '✓' | '○' | '⚠'; prefix: string; status: string; to: string; strong: boolean }

function status(st: SetupStepState, s: SetupState): string {
  const missing = st.missing ?? []
  switch (st.id) {
    case 'cv': {
      if (st.done) return 'CV uploaded and details saved'
      const labels = missing.map((m) => CV_LABELS[m] ?? m)
      return labels.length === 1 ? `${cap(labels[0])} missing` : `Still needed: ${labels.join(', ')}`
    }
    case 'look':
      if (st.done) return 'Career fields and location set'
      return missing.length === 1 ? (missing[0] === 'location' ? 'Location missing' : 'Career fields missing') : 'Career fields and location missing'
    case 'reed':
      return st.warning ? 'Reed rejected the key: check it' : st.done ? 'Reed key saved' : 'Reed key missing'
    case 'adzuna':
      return st.warning ? 'Adzuna rejected the keys: check them' : st.done ? 'Adzuna connected' : 'Adzuna not connected'
    case 'gmail':
      return st.warning ? 'Gmail login failed: reconnect' : st.done ? `Connected as ${s.gmail_address}` : 'Gmail not connected'
    case 'alerts': {
      const boards = st.boards ?? {}
      if (BOARD_NAMES.some(([id]) => boards[id])) return BOARD_NAMES.map(([id, name]) => `${name} ${boards[id] ? '✓' : '○'}`).join(' · ')
      return s.gmail_address ? 'Waiting for the first alert email' : 'Connect Gmail first (step 5)'
    }
    case 'signin':
      return st.done ? 'Done' : 'Not done yet'
    case 'cover':
      return st.done ? 'Your cover letter is saved' : 'Using the standard letter'
    case 'answers':
      return st.done ? 'You have saved answers' : 'No saved answers yet'
  }
}

// Where the row's Go to button lands: the first thing still missing.
function target(st: SetupStepState): string {
  const missing = st.missing ?? []
  switch (st.id) {
    case 'cv':
      return missing.includes('cv') || !missing.length ? '/profile#your-cv' : `/profile${CV_FIELD_ID[missing[0]]}`
    case 'look':
      return missing.length === 1 && missing[0] === 'location' ? '/settings#location' : '/settings#career-fields'
    case 'reed':
      return '/settings#reed-key'
    case 'adzuna':
      return '/settings#adzuna'
    case 'gmail':
    case 'alerts':
      return '/settings#gmail'
    case 'signin':
      return '/settings#google-signin'
    case 'cover':
      return '/profile#cover-letter'
    case 'answers':
      return '/profile#saved-answers'
  }
}

export function rowView(st: SetupStepState, s: SetupState): RowView {
  const glyph = st.warning ? '⚠' : st.done ? '✓' : '○'
  const prefix = st.warning ? 'Needs attention: ' : st.done ? 'Done: ' : 'Not done: '
  return { title: STEP_TITLES[st.id], glyph, prefix, status: status(st, s), to: target(st), strong: !st.done || !!st.warning }
}

// 07-04 opens this row once, on the first response; a warning step counts as done.
export const firstOpenId = (s: SetupState): StepId | null => s.steps.find((st) => !st.done)?.id ?? null

export function progressLine(s: SetupState): string {
  const r = s.steps.filter((st) => st.required && !st.done).length
  const left = r === 0 ? 'All required steps are done.' : `${r} required ${r === 1 ? 'step' : 'steps'} left.`
  return `${s.steps.filter((st) => st.done).length} of ${s.steps.length} steps done. ${left}`
}

export function introText(s: SetupState): string {
  const open = s.steps.some((st) => st.required && !st.done)
  const middle = open ? 'Steps 1, 2 and 5 are needed.' : 'The needed steps are done.'
  return `Job Helper needs a few things before it can find jobs and fill in applications for you. ${middle} The rest are optional but help a lot. You can come back here any time from the Setup link.`
}

export const allDone = (s: SetupState) => s.steps.every((st) => st.done && !st.warning)
