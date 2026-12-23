import { useEffect, useMemo, useRef, useState } from 'react'
import { request } from '../api.ts'
import ChipGroup from '../components/ChipGroup.tsx'
import MonitoringSwitch from '../components/MonitoringSwitch.tsx'
import QuestionsBox from '../components/QuestionsBox.tsx'
import QueueRow from '../components/QueueRow.tsx'
import UndoToast from '../components/UndoToast.tsx'
import { messageFor } from '../lib/errors.ts'
import { sourceLabel } from '../lib/jobText.ts'
import { arrange, mergeQueue, splitQueue, toQueueJob } from '../lib/queue.ts'
import type { Order, QueueJob, Question } from '../lib/queue.ts'
import { onLinkClick, useHashTarget } from '../router.ts'
import { useJobActions } from '../useJobActions.ts'
import { usePoll } from '../usePoll.ts'

// ponytail: `hidden` is never pruned within a session (it stays tiny); it resets on reload.
export default function Queue() {
  const queue = usePoll<QueueJob[]>('/api/queue', 5000)
  const { data, error } = queue
  const questions = usePoll<Question[]>('/api/questions', 5000) // its own poll: one failing endpoint never blanks the other
  const autofill = usePoll<{ problem: string }>('/api/autofill', 5000)
  const expired = usePoll<{ id: number; title: string; company: string }[]>('/api/queue/expired', 30000)
  const [order, setOrder] = useState<Order>('newest')
  const [siteChips, setSiteChips] = useState<string[]>([])
  const [hidden, setHidden] = useState<Set<number>>(new Set())
  const [extra, setExtra] = useState<Record<number, QueueJob>>({}) // rows newer than the last poll: a job just opened, a failed action returning, an Undo
  const [opening, setOpening] = useState<Set<number>>(new Set())
  const [openErrors, setOpenErrors] = useState<Record<number, string>>({})
  const focusId = useRef<number | null>(null)
  useHashTarget(!!data && !!questions.data) // QuestionsBox only renders once both polls have answered

  const [seen, setSeen] = useState(data)
  if (seen !== data) {
    setSeen(data) // a fresh poll is newer than any override
    setExtra({})
  }
  const rows = useMemo(() => mergeQueue(data ?? [], hidden, extra), [data, hidden, extra])
  const flag = (set: (f: (s: Set<number>) => Set<number>) => void, id: number, on: boolean) =>
    set((s) => {
      const n = new Set(s)
      if (on) n.add(id)
      else n.delete(id)
      return n
    })
  const actions = useJobActions<QueueJob>({
    shown: rows,
    hide: (id) => flag(setHidden, id, true),
    put: (job) => {
      flag(setHidden, job.id, false)
      setExtra((e) => ({ ...e, [job.id]: job })) // the next poll puts it in server order; no refresh here, or a 409 would drop the row with its error
    },
    focusPrefix: 'continue-',
    fromApi: toQueueJob,
  })
  const { toast } = actions

  // After the row has rendered in its group: Continue moves it between the two sections.
  useEffect(() => {
    if (focusId.current === null) return
    document.getElementById('continue-' + focusId.current)?.focus()
    focusId.current = null
  }, [rows])

  const open = async (job: QueueJob) => {
    flag(setOpening, job.id, true)
    setOpenErrors((o) => ({ ...o, [job.id]: '' }))
    try {
      const row = await request<QueueJob>('POST', `/api/jobs/${job.id}/open`)
      focusId.current = job.id
      setExtra((e) => ({ ...e, [job.id]: row }))
      queue.refresh()
    } catch (e) {
      setOpenErrors((o) => ({ ...o, [job.id]: messageFor(e, 'Could not open this job. Is the app still running? Try again.') }))
    }
    flag(setOpening, job.id, false) // same tick as the success updates, so the button is enabled when focus lands
  }

  const sites = [...new Set(rows.map((r) => r.source))].sort()
  const chosen = siteChips.filter((s) => sites.includes(s)) // a site whose last job left has no chip to switch it off
  const { open: openNow, waiting } = splitQueue(arrange(rows, order, chosen))
  const ids = [...openNow, ...waiting].filter((j) => !actions.leaving.has(j.id)).map((j) => j.id)
  const list = (jobs: QueueJob[]) => (
    <ul className="queue-list">
      {jobs.map((j) => (
        <QueueRow
          key={j.id}
          job={j}
          error={actions.errors[j.id] || openErrors[j.id]}
          opening={opening.has(j.id)}
          leaving={actions.leaving.has(j.id)}
          onContinue={() => open(j)}
          onSkip={() => actions.act(j, 'skip', ids)}
          onApplied={() => actions.act(j, 'applied', ids)}
        />
      ))}
    </ul>
  )

  return (
    <>
      <h1 tabIndex={-1}>Apply queue</h1>
      <p>Job Helper opens each application and fills in what it can. You check it and click Submit yourself.</p>
      <p className="hint queue-hint">Prefer to do it yourself? Open listing myself opens the job listing in a new tab and fills nothing in. Click Mark as applied when you have finished.</p>
      <MonitoringSwitch />
      {((data && error) || (questions.data && questions.error)) && <p role="status">Could not refresh. Showing the last list. Trying again soon.</p>}
      {!!expired.data?.length && (
        <p className="queue-hint">
          Removed this week because the {expired.data.length === 1 ? 'job has' : 'jobs have'} closed: {expired.data.map((j) => (j.company ? `${j.title} at ${j.company}` : j.title)).join(', ')}.
        </p>
      )}
      <div aria-busy={!data && !error}>
        {!data && !error && <p role="status">Loading your queue…</p>}
        {!data && error && (
          <div role="alert">
            <p>Could not load your queue. Is the app still running?</p>
            <button type="button" className="btn btn-secondary" onClick={queue.refresh}>Try again</button>
          </div>
        )}
        {data && questions.data && questions.data.length > 0 && (
          <QuestionsBox
            questions={questions.data}
            onSaved={() => {
              actions.notify('Saved your answer. Open forms that ask it are being filled in.')
              queue.refresh()
              questions.refresh()
            }}
          />
        )}
        {data && rows.length === 0 && !questions.data?.length && (
          <div className="empty-panel">
            <h2>Your Apply queue is empty</h2>
            <p>Add jobs from the Jobs page. Job Helper opens the application and fills in what it can, then you check it and click Submit.</p>
            <a className="accent-link" href="/" onClick={onLinkClick}>Go to Jobs</a>
          </div>
        )}
        {data && rows.length > 0 && (
          <>
            {autofill.data?.problem && rows.some((r) => !r.open) && (
              <div className="notice-bad" role="alert">
                <h2>Job Helper cannot open its browser</h2>
                <p>Your jobs are safe and waiting. The problem: {autofill.data.problem}.</p>
                <p>Check that Microsoft Edge or Google Chrome is installed, and close any browser window Job Helper opened earlier. Then click Continue applying.</p>
              </div>
            )}
            <div className="queue-filter">
              <div className="field">
                <label htmlFor="queue-order">Sort by</label>
                <select id="queue-order" value={order} onChange={(e) => setOrder(e.target.value as Order)}>
                  <option value="newest">Newest first</option>
                  <option value="oldest">Oldest first</option>
                </select>
              </div>
              {sites.length > 1 && <ChipGroup label="Job sites" all="All sites" options={sites} selected={chosen} onChange={setSiteChips} text={sourceLabel} />}
            </div>
            <section>
              <h2>Open now ({openNow.length})</h2>
              {openNow.length === 0 && <p className="hint">Nothing is open right now. Click Continue applying on a job below to open it.</p>}
              {openNow.length > 0 && list(openNow)}
            </section>
            {waiting.length > 0 && (
              <section>
                <h2>Waiting ({waiting.length})</h2>
                {list(waiting)}
              </section>
            )}
          </>
        )}
      </div>
      <div className="toast-region" role="status" aria-live="polite">
        {toast && <UndoToast key={toast.key} text={toast.text} undoing={toast.undoing} onUndo={toast.failed ? undefined : actions.undo} onClose={actions.closeToast} />}
      </div>
    </>
  )
}
