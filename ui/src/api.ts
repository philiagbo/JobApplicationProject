import { NetworkError, errorText } from './lib/errors.ts'

export type Summary = {
  salary_text: string
  salary_annual: number | null
  currency: string | null
  job_type: string | null
  remote: string | null
  years_experience: number | null
  what_youd_do: string[]
  what_they_want: string[]
  partial_info: boolean
}

export type Job = {
  id: number
  url: string
  source: string
  title: string
  company: string
  location: string
  salary: string
  description: string
  summary: Summary
  score: number
  pros: string[]
  cons: string[]
  status: string
  created_at: string
  status_changed_at: string
  details_status?: string
}

export type Settings = {
  career_fields: string[]
  known_skills: string[]
  excluded_words: string[]
  min_salary: number
  location: string
  watched_companies: string[]
  reed_api_key: string
  gmail_poll_minutes: number
  api_poll_minutes: number
  cover_letter_template: string
}

export type Profile = { name: string; email: string; phone: string; linkedin: string; skills: string[]; cv_file: string; cover_letter: string; cover_letter_default: string }

export type SourceEntry = {
  last_poll: string
  ok: boolean
  last_ok_at: string | null
  error: string | null
  new?: number
}

export type WatcherStatus = {
  running: boolean
  fetching: boolean
  sources: Partial<Record<'reed' | 'adzuna' | 'remotive' | 'gmail', SourceEntry>>
}

export type FetchResult = {
  new: number
  by_source: Record<string, number>
  errors: Record<string, string>
}

export type GmailState = { address: string; connected: boolean }

// PUT also sends the live search that proved the keys work. GET and DELETE send only `connected`.
export type AdzunaState = { connected: boolean; jobs?: number; field?: string; location?: string }

// GET /api/adzuna/companies lists who is hiring; with ?name=X it answers {name, count} when Adzuna has jobs under that name.
export type CompanySuggestion = { name: string; count: number }

export type StepId = 'cv' | 'look' | 'reed' | 'adzuna' | 'gmail' | 'alerts' | 'signin' | 'cover' | 'answers'
export type SetupStepState = { id: StepId; required: boolean; done: boolean; missing?: string[]; warning?: boolean; boards?: Record<string, boolean> }
export type SetupState = { skipped: boolean; browser_found: boolean; gmail_address: string; steps: SetupStepState[] }

// Relative /api/ paths only: the app talks to its own Flask server and nothing else.
export async function request<T>(method: string, url: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let r: Response
  // A FormData body goes as-is with no Content-Type, so the browser adds the multipart boundary.
  const json = body !== undefined && !(body instanceof FormData)
  try {
    r = await fetch(url, {
      method,
      signal,
      headers: json ? { 'Content-Type': 'application/json' } : undefined,
      body: json ? JSON.stringify(body) : (body as FormData | undefined),
    })
  } catch {
    throw new NetworkError()
  }
  const data = await r.json().catch(() => null)
  if (!r.ok) throw new Error(errorText(r.status, data))
  return data as T
}
