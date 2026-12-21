// A hex value of exactly this length that is not part of a longer word or number. Adzuna's ID is 8 characters and its key 32 (checked 2026-12-21).
const hex = (n: number) => new RegExp(`(?<![0-9a-z])[0-9a-f]{${n}}(?![0-9a-z])`, 'i')

export function splitPaste(text: string): { id?: string; key?: string } {
  const id = text.match(hex(8))?.[0]
  const key = text.match(hex(32))?.[0]
  return { ...(id && { id }), ...(key && { key }) }
}

export function connectedLine(r: { jobs: number; field: string; location: string }): string {
  if (!r.field) return 'Adzuna connected. Add a career field to start finding jobs.'
  const place = r.location ? ` near ${r.location}` : ''
  return `Adzuna connected. It has ${r.jobs.toLocaleString('en-GB')} ${r.field} ${r.jobs === 1 ? 'job' : 'jobs'}${place} right now.`
}
