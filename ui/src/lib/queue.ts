import type { Job } from '../api.ts'

export type QueueJob = { id: number; title: string; company: string; location: string; url: string; source: string; status: string; reason: string; open: boolean }

export type Order = 'newest' | 'oldest'

// The server sends oldest queued first. No sites chosen means all of them.
export function arrange(rows: QueueJob[], order: Order, sites: string[]): QueueJob[] {
  const kept = rows.filter((r) => sites.length === 0 || sites.includes(r.source))
  return order === 'newest' ? kept.reverse() : kept
}

// Both groups keep the order they are given; a status change never reorders a row.
export function splitQueue(rows: QueueJob[]): { open: QueueJob[]; waiting: QueueJob[] } {
  return { open: rows.filter((r) => r.open), waiting: rows.filter((r) => !r.open) }
}

// The status word, its glyph and the reason line under it (06-UI-SPEC Job rows). glyph is aria-hidden in the UI.
export function statusLine(status: string, reason: string): { word: string; glyph: '' | '✓' | '!'; ok: boolean; reason: string } {
  switch (status) {
    case 'queued':
      return { word: 'Waiting', glyph: '', ok: false, reason: 'Not open. Click Continue applying to open it.' }
    case 'filling':
      return { word: 'Filling in the form…', glyph: '', ok: false, reason: '' }
    case 'ready':
      return { word: 'Ready to submit', glyph: '✓', ok: true, reason: 'Check it in the tab, then click Submit there.' }
    case 'needs_input':
      return { word: 'Needs your input', glyph: '!', ok: false, reason }
    default:
      return { word: 'Working', glyph: '', ok: false, reason: '' }
  }
}

export const metaLine = (company: string, location: string) => [company, location].filter(Boolean).join(' · ')

// aria-label that starts with the visible text (WCAG 2.5.3).
export const actionLabel = (verb: string, title: string, company: string) => `${verb}: ${title}${company ? ` at ${company}` : ''}`

// A job dict (from /undo) as a queue row.
export const toQueueJob = (job: Job & { fill_reason?: string }): QueueJob => ({
  id: job.id,
  title: job.title,
  company: job.company,
  location: job.location,
  url: job.url,
  source: job.source,
  status: job.status,
  reason: job.fill_reason ?? '',
  open: job.status !== 'queued',
})

// Poll rows without the hidden ids; an override replaces its row, one the poll lacks yet goes last.
export function mergeQueue(rows: QueueJob[], hidden: Set<number>, extra: Record<number, QueueJob>): QueueJob[] {
  const kept = rows.filter((r) => !hidden.has(r.id)).map((r) => extra[r.id] ?? r)
  const seen = new Set(rows.map((r) => r.id))
  return [...kept, ...Object.values(extra).filter((r) => !seen.has(r.id) && !hidden.has(r.id))]
}

// A question the forms asked that has no saved answer (GET /api/questions). `question` is the normalised key: post it back unchanged.
export type Question = { question: string; times_seen: number; options: string[] | null }

// How the answer is offered: the form's own choices as radios (1 to 4) or a select (5 or more), else a text box.
export const choiceMode = (options: string[] | null | undefined): 'text' | 'radio' | 'select' =>
  !options || options.length === 0 ? 'text' : options.length < 5 ? 'radio' : 'select'

export const timesAsked = (n: number) => `Asked in ${n} application${n === 1 ? '' : 's'}`

// Display only; the key posted back is never changed.
export const displayQuestion = (q: Question) => q.question.charAt(0).toUpperCase() + q.question.slice(1)
