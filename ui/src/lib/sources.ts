import type { FetchResult, SourceEntry } from '../api.ts'

const NAMES: Record<string, string> = { reed: 'Reed', adzuna: 'Adzuna', remotive: 'Remotive', gmail: 'Gmail alerts' }

export function sourceName(key: string): string {
  return NAMES[key] ?? key.charAt(0).toUpperCase() + key.slice(1)
}

// Only sources with new jobs are listed; each failed source gets its own `! Name: error` line.
export function checkLines(r: FetchResult): string[] {
  const parts = Object.entries(r.by_source).filter(([, n]) => n > 0).map(([k, n]) => `${sourceName(k)} ${n}`)
  const head = r.new === 0 ? 'No new jobs found.' : `${r.new} new ${r.new === 1 ? 'job' : 'jobs'} found (${parts.join(', ')}).`
  return [`Check finished. ${head}`, ...Object.entries(r.errors).map(([k, e]) => `! ${sourceName(k)}: ${e}`)]
}

const plural = (n: number, unit: string) => `${n} ${unit}${n === 1 ? '' : 's'} ago`

export function relativeTime(iso: string, now: number): string {
  const t = Date.parse(iso)
  if (Number.isNaN(t)) return ''
  const s = Math.max(0, Math.floor((now - t) / 1000))
  if (s < 60) return 'just now'
  if (s < 3600) return plural(Math.floor(s / 60), 'minute')
  if (s < 86400) return plural(Math.floor(s / 3600), 'hour')
  return plural(Math.floor(s / 86400), 'day')
}

type Opts = { hasReedKey: boolean; adzunaConnected: boolean; gmailConnected: boolean }

// Everything one source row shows; the setup hints win over any stored entry.
export function sourceRow(key: string, entry: SourceEntry | undefined, opts: Opts, now: number) {
  const row = { status: '', glyph: '', error: '', note: '', when: '', whenIso: null as string | null, found: '' }
  if (key === 'reed' && !opts.hasReedKey) return { ...row, status: 'Needs an API key (add one above)' }
  if ((key === 'gmail' && !opts.gmailConnected) || (key === 'adzuna' && !opts.adzunaConnected)) return { ...row, status: 'Not connected' }
  if (!entry) return { ...row, status: key === 'adzuna' ? 'Connected. Checked about twice a day.' : 'Not checked yet' }
  if (entry.new) row.found = `Found ${entry.new} new ${entry.new === 1 ? 'job' : 'jobs'} last time.`
  if (entry.ok) {
    return { ...row, status: 'Working', glyph: '✓', when: `Last checked ${relativeTime(entry.last_poll, now)}`, whenIso: entry.last_poll, note: entry.error ? `Note: ${entry.error}` : '' }
  }
  const worked = entry.last_ok_at
  return { ...row, status: 'Problem', glyph: '!', error: entry.error ?? '', when: worked ? `Last worked ${relativeTime(worked, now)}` : 'Has not worked yet', whenIso: worked }
}
