import type { Settings } from '../api.ts'

// Numbers stay as the text the person typed so "1.5" can be rejected instead of rounded.
export type Form = {
  career_fields: string[]
  excluded_words: string[]
  min_salary: string
  location: string
  reed_api_key: string
  api_poll_minutes: string
  gmail_poll_minutes: string
}

export function formFrom(s: Settings): Form {
  return {
    career_fields: s.career_fields,
    excluded_words: s.excluded_words,
    min_salary: String(s.min_salary),
    location: s.location,
    reed_api_key: s.reed_api_key,
    api_poll_minutes: String(s.api_poll_minutes),
    gmail_poll_minutes: String(s.gmail_poll_minutes),
  }
}

// Only call this when every number passes wholeNumberError.
export function payloadFrom(f: Form) {
  return {
    career_fields: f.career_fields,
    excluded_words: f.excluded_words,
    min_salary: Number(f.min_salary.trim()),
    location: f.location,
    reed_api_key: f.reed_api_key,
    api_poll_minutes: Number(f.api_poll_minutes.trim()),
    gmail_poll_minutes: Number(f.gmail_poll_minutes.trim()),
  }
}

export function isDirty(f: Form, saved: Form): boolean {
  return JSON.stringify(f) !== JSON.stringify(saved)
}

// '' means valid. Digits only after trimming, so 1.5, 1e3 and empty are rejected rather than rounded.
export function wholeNumberError(value: string, min: 0 | 1): string {
  const v = value.trim()
  if (/^\d+$/.test(v) && Number.isSafeInteger(Number(v)) && Number(v) >= min) return ''
  return min === 0 ? 'Enter a whole number, 0 or more.' : 'Enter a whole number, 1 or more.'
}

// Returns the same array when nothing is added, so callers can skip a re-render.
export function addTag(tags: string[], text: string): string[] {
  const t = text.trim()
  if (!t || tags.some((x) => x.toLowerCase() === t.toLowerCase())) return tags
  return [...tags, t]
}
