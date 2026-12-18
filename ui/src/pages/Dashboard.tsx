import SourceTable from '../components/SourceTable.tsx'
import StatTiles from '../components/StatTiles.tsx'
import WaitingTiles from '../components/WaitingTiles.tsx'
import { isEmpty } from '../lib/dashboard.ts'
import type { Stats } from '../lib/dashboard.ts'
import { onLinkClick } from '../router.ts'
import { usePoll } from '../usePoll.ts'

export default function Dashboard() {
  const stats = usePoll<Stats>('/api/stats')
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
        {data && <WaitingTiles waiting={data.waiting} />}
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
    </>
  )
}
