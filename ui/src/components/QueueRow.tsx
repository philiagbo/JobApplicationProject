import { useEffect, useRef, useState } from 'react'
import { actionLabel, metaLine, statusLine } from '../lib/queue.ts'
import type { QueueJob } from '../lib/queue.ts'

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
  const [confirm, setConfirm] = useState(false)
  const appliedBtn = useRef<HTMLButtonElement>(null)
  const restore = useRef(false)
  const s = statusLine(job.status, job.reason)
  const meta = metaLine(job.company, job.location)
  const errId = `queue-error-${job.id}`
  const described = error ? errId : undefined

  // Closing the confirm puts focus back on Mark as applied once it has rendered again.
  useEffect(() => {
    if (!confirm && restore.current) {
      restore.current = false
      appliedBtn.current?.focus()
    }
  }, [confirm])
  const cancel = () => {
    restore.current = true
    setConfirm(false)
  }

  return (
    <li className={leaving ? 'job-row is-leaving' : 'job-row'}>
      <div>
        <article className="queue-row">
          <h3>{job.title}</h3>
          {meta && <p className="job-meta">{meta}</p>}
          <div className="queue-status" aria-live="polite">
            <p className={s.ok ? 'queue-word msg-ok' : 'queue-word'}>
              {s.glyph && <span aria-hidden="true">{s.glyph} </span>}
              {s.word}
            </p>
            {s.reason && <p>{s.reason}</p>}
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
              <p>{`Mark "${job.title}" as applied? It will leave this page. Its tab stays open.`}</p>
              <div className="queue-actions">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => {
                    setConfirm(false)
                    onApplied()
                  }}
                >
                  Yes, mark as applied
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
              <button type="button" className="btn btn-secondary" aria-label={actionLabel('Skip job', job.title, job.company)} aria-describedby={described} onClick={onSkip}>
                Skip job
              </button>
              <button
                type="button"
                ref={appliedBtn}
                className="btn btn-secondary"
                aria-label={actionLabel('Mark as applied', job.title, job.company)}
                aria-describedby={described}
                onClick={() => setConfirm(true)}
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
