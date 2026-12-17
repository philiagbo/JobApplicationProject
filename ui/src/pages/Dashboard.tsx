import { useCallback, useState } from 'react'
import QuestionsBox from '../components/QuestionsBox.tsx'
import SourceTable from '../components/SourceTable.tsx'
import StatTiles from '../components/StatTiles.tsx'
import UndoToast from '../components/UndoToast.tsx'
import { isEmpty } from '../lib/dashboard.ts'
import type { Stats } from '../lib/dashboard.ts'
import type { Question } from '../lib/queue.ts'
import { onLinkClick } from '../router.ts'
import { usePoll } from '../usePoll.ts'

const GAPS_HINT = 'Job Helper has seen these questions on application forms and has no saved answer yet. Answer once and it uses your answer from now on.'

export default function Dashboard() {
  const stats = usePoll<Stats>('/api/stats')
  const gaps = usePoll<Question[]>('/api/questions?all=1')
  const [toast, setToast] = useState<{ key: number; text: string } | null>(null)
  const closeToast = useCallback(() => setToast(null), [])
  const { data, error } = stats
  return (
    <>
      <h1 tabIndex={-1}>Dashboard</h1>
      {data && error && <p role="status">Could not refresh. Showing the last numbers. Trying again soon.</p>}
      <div aria-busy={!data && !error}>
        {!data && !error && <p role="status">Loading your dashboard…</p>}
        {!data && error && (
          <div role="alert">
            <p>Could not load your dashboard. Is the app still running?</p>
            <button type="button" className="btn btn-secondary" onClick={stats.refresh}>Try loading again</button>
          </div>
        )}
        {data && <StatTiles stats={data} />}
        {data && isEmpty(data) && (
          <div className="panel">
            <p>No jobs found in the last 2 weeks.</p>
            <p>If you are new here, finish Setup so Job Helper can start looking. Otherwise check What to look for in Settings.</p>
            <p className="note-links">
              <a className="accent-link" href="/setup" onClick={onLinkClick}>Go to Setup</a>
              <a className="accent-link" href="/settings" onClick={onLinkClick}>Go to Settings</a>
            </p>
          </div>
        )}
        {data && <SourceTable stats={data} />}
      </div>
      {!gaps.data && gaps.error && (
        <div role="alert">
          <p>Could not load your profile gaps. Is the app still running?</p>
          <button type="button" className="btn btn-secondary" onClick={gaps.refresh}>Try loading again</button>
        </div>
      )}
      {gaps.data && gaps.data.length > 0 && (
        <QuestionsBox
          heading="Profile gaps"
          hint={GAPS_HINT}
          questions={gaps.data}
          onSaved={() => {
            setToast({ key: Date.now(), text: 'Saved your answer. Job Helper will use it from now on.' })
            gaps.refresh()
          }}
        />
      )}
      <div className="toast-region" role="status" aria-live="polite">
        {toast && <UndoToast key={toast.key} text={toast.text} onClose={closeToast} />}
      </div>
    </>
  )
}
