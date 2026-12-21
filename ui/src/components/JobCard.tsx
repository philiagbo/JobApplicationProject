import { useState } from 'react'
import type { Job } from '../api.ts'
import { experienceText, metaLine, safeHref } from '../lib/jobText.ts'
import PartialInfoBadge from './PartialInfoBadge.tsx'
import PasteDescription from './PasteDescription.tsx'
import SourceLabel from './SourceLabel.tsx'

function Reasons({ title, mark, items }: { title: string; mark: string; items: string[] }) {
  if (!items.length) return null
  return (
    <div>
      <h3>{title}</h3>
      <ul className="reasons">
        {items.map((t, i) => (
          <li key={i}>
            <span className={`mark ${mark === '+' ? 'mark-pro' : 'mark-con'}`} aria-hidden="true">{mark}</span>
            {t}
          </li>
        ))}
      </ul>
    </div>
  )
}

function Bullets({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null
  return (
    <div>
      <h3>{title}</h3>
      <ul className="bullets">
        {items.map((t, i) => (
          <li key={i}>{t}</li>
        ))}
      </ul>
    </div>
  )
}

// No list-parent assumption: the swipe deck reuses this card with actions={false} and its own buttons.
type Props = { job: Job; onUpdated: (job: Job) => void; onAction: (job: Job, action: 'dismiss' | 'queue') => void; error?: string; actions?: boolean }

export default function JobCard({ job, onUpdated, onAction, error, actions = true }: Props) {
  const [open, setOpen] = useState(false)
  const s = job.summary
  const href = safeHref(job.url)
  const facts: [string, string][] = [
    ['Job type', s.job_type],
    ['Remote', s.remote],
    ['Experience', s.years_experience === null ? null : experienceText(s.years_experience)],
  ].filter((p): p is [string, string] => p[1] !== null && p[1] !== '')
  const noDetails = !s.what_youd_do.length && !s.what_they_want.length && !facts.length
  const who = `${job.title}${job.company ? ` at ${job.company}` : ''}`
  const cut = (items: string[]) => (open ? items : items.slice(0, 3))

  return (
    <article className="job-card">
      <div className="score" role="img" aria-label={`Match score ${job.score} out of 100`}>
        <span className="score-num">{job.score}</span>
        <span className="score-cap">match</span>
      </div>
      <div className="job-head">
        <h2 className="job-title">{job.title}</h2>
        <p className="job-meta">{metaLine(job)}</p>
        <p className="job-meta">
          via <SourceLabel source={job.source} /> {s.partial_info && <PartialInfoBadge />}
        </p>
      </div>
      <div className="reasons-row">
        <Reasons title="Pros" mark="+" items={cut(job.pros)} />
        <Reasons title="Cons" mark="−" items={cut(job.cons)} />
      </div>
      <div className="job-actions">
        <button
          type="button"
          className="btn btn-text"
          id={`more-${job.id}`}
          aria-expanded={open}
          aria-controls={`details-${job.id}`}
          aria-label={`${open ? 'Fewer' : 'More'} details: ${job.title}`}
          onClick={() => setOpen(!open)}
        >
          {open ? 'Fewer details' : 'More details'}
        </button>
        {href && (
          <a className="listing-link" href={href} target="_blank" rel="noopener noreferrer">
            Open listing<span className="visually-hidden"> (opens in a new tab)</span>
          </a>
        )}
        {actions && (
          <div className="job-actions-end">
            <button type="button" className="btn btn-secondary" aria-label={`Dismiss job: ${who}`} onClick={() => onAction(job, 'dismiss')}>
              Dismiss job
            </button>
            <button type="button" className="btn btn-strong" aria-label={`Add to queue: ${who}`} onClick={() => onAction(job, 'queue')}>
              Add to queue
            </button>
          </div>
        )}
      </div>
      {error && (
        <p className="job-error msg-bad" role="alert">
          {error}
        </p>
      )}
      <div id={`details-${job.id}`} className="job-details" hidden={!open}>
        <Bullets title="What you'd do" items={s.what_youd_do} />
        <Bullets title="What they want" items={s.what_they_want} />
        {facts.length > 0 && (
          <dl>
            {facts.map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        )}
        {noDetails && <p>No extra details were found in this listing. Open the listing to read more.</p>}
        <PasteDescription job={job} onSaved={onUpdated} />
      </div>
    </article>
  )
}
