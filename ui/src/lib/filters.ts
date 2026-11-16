import type { Job } from '../api.ts'

const norm = (s: string) => s.normalize().toLowerCase()

// ponytail: substring match, no word boundaries and no accent folding. Upgrade to a word-boundary match only if wrong hits show up.
export function matches(job: Job, chips: string[], search: string): boolean {
  const title = norm(job.title)
  const q = norm(search.trim())
  const chipOk = chips.length === 0 || chips.some((c) => title.includes(norm(c)))
  return chipOk && (q === '' || title.includes(q) || norm(job.company).includes(q))
}
