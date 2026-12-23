import { useEffect, useRef, useState } from 'react'
import { safeHref } from '../lib/jobText.ts'
import { actionLabel, metaLine, statusLine } from '../lib/queue.ts'
import type { QueueJob } from '../lib/queue.ts'
import SourceLabel from './SourceLabel.tsx'

type Props = {
  job: QueueJob
  error?: string
  opening: boolean
  leaving: boolean
  onContinue: () => void
  onSkip: () => void
  onApplied: () => void
}

export default function QueueRow({ job, error, opening, leaving, onContinue, onSkip, onApplied }: Props) {
  const [confirm, setConfirm] = useState<'skip' | 'applied' | null>(null)
  const skipBtn = useRef<HTMLButtonElement>(null)
  const appliedBtn = useRef<HTMLButtonElement>(null)
  const restore = useRef<'skip' | 'applied' | null>(null)
  const href = safeHref(job.url)
  const s = statusLine(job.status, job.reason)
  const meta = metaLine(job.company, job.location)
  const errId = `queue-error-${job.id}`
  const described = error ? errId : undefined

  // Closing the confirm puts focus back on the button that opened it once that has rendered again.
  useEffect(() => {
    if (confirm || !restore.current) return
    ;(restore.current === 'skip' ? skipBtn : appliedBtn).current?.focus()
    restore.current = null
  }, [confirm])
  const cancel = () => {
    restore.current = confirm
    setConfirm(null)
  }

  return (
    <li className={leaving ? 'job-row is-leaving' : 'job-row'}>
      <div>
        <article className="queue-row">
          <h3>{job.title}</h3>
          {meta && <p className="job-meta">{meta}</p>}
          {job.source === 'adzuna' && (
            <p className="job-meta">
              via <SourceLabel source={job.source} />
            </p>
          )}
          {/* Waiting rows sit under the Waiting heading, so they show no status; the live region stays to announce the next one. */}
          <div className="queue-status" aria-live="polite">
            {job.status !== 'queued' && (
              <>
                <p className={s.ok ? 'queue-word msg-ok' : 'queue-word'}>
                  {s.glyph && <span aria-hidden="true">{s.glyph} </span>}
                  {s.word}
                </p>
                {s.reason && <p>{s.reason}</p>}
              </>
            )}
          </div>
          {error && (
            <p id={errId} className="job-error msg-bad" role="alert">
              {error}
            </p>
          )}
          {confirm ? (
            <div
              className="queue-confirm"
              onKeyDown={(e) => {
                if (e.key === 'Escape') cancel()
              }}
            >
              <p>
                {confirm === 'skip'
                  ? `Skip "${job.title}"? Its tab will close, and anything you typed there will be lost.`
                  : `Mark "${job.title}" as applied? It will leave this page. Its tab stays open.`}
              </p>
              <div className="queue-actions">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => {
                    setConfirm(null)
                    if (confirm === 'skip') onSkip()
                    else onApplied()
                  }}
                >
                  {confirm === 'skip' ? 'Yes, skip it' : 'Yes, mark as applied'}
                </button>
                <button type="button" className="btn btn-text" autoFocus onClick={cancel}>
                  Not yet
                </button>
              </div>
            </div>
          ) : (
            <div className="queue-actions">
              <button
                type="button"
                id={`continue-${job.id}`}
                className="btn btn-strong"
                aria-label={opening ? undefined : actionLabel('Continue applying', job.title, job.company)}
                aria-describedby={described}
                disabled={opening}
                onClick={onContinue}
              >
                {opening ? 'Opening…' : 'Continue applying'}
              </button>
              {href && (
                <a className="btn btn-text" href={href} target="_blank" rel="noopener noreferrer" aria-label={`${actionLabel('Open listing myself', job.title, job.company)} (opens in a new tab)`}>
                  Open listing myself
                </a>
              )}
              <button
                type="button"
                ref={skipBtn}
                className="btn btn-text"
                aria-label={actionLabel('Skip job', job.title, job.company)}
                aria-describedby={described}
                onClick={() => (job.open ? setConfirm('skip') : onSkip())} // only an open tab can lose what was typed
              >
                Skip job
              </button>
              <button
                type="button"
                ref={appliedBtn}
                className="btn btn-text"
                aria-label={actionLabel('Mark as applied', job.title, job.company)}
                aria-describedby={described}
                onClick={() => setConfirm('applied')}
              >
                Mark as applied
              </button>
            </div>
          )}
        </article>
      </div>
    </li>
  )
}
