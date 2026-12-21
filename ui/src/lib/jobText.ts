import type { Job } from '../api.ts'

const SOURCES: Record<string, string> = {
  reed: 'Reed',
  adzuna: 'Adzuna',
  remotive: 'Remotive',
  linkedin: 'LinkedIn',
  indeed: 'Indeed',
  'cv-library': 'CV-Library',
  totaljobs: 'Totaljobs',
}

export const sourceLabel = (source: string) => SOURCES[source] ?? source.charAt(0).toUpperCase() + source.slice(1)

export const metaLine = (job: Job) =>
  [job.company, job.location, job.salary || job.summary.salary_text || 'Salary not listed'].filter(Boolean).join(' · ')

export const experienceText = (n: number) => `${n} ${n === 1 ? 'year' : 'years'}`

// The server does not check the URL scheme, so a scraped `javascript:` link must never reach an href.
export const safeHref = (url: string) => (/^https?:\/\//i.test(url) ? url : null)

export const countLine = (shown: number, total: number) =>
  shown === total ? `${total} ${total === 1 ? 'job' : 'jobs'}` : `Showing ${shown} of ${total} jobs`
