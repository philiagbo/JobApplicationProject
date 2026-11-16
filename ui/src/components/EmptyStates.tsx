import type { ReactNode } from 'react'
import { onLinkClick } from '../router.ts'

function Panel({ heading, body, children }: { heading: string; body: string; children?: ReactNode }) {
  return (
    <div className="empty-panel">
      <h2>{heading}</h2>
      <p>{body}</p>
      {children}
    </div>
  )
}

const settingsLink = (
  <a className="accent-link" href="/settings" onClick={onLinkClick}>Go to Settings</a>
)

// fields null = still loading (nothing shows) or failed (the load error shows).
export default function EmptyStates({ fields, failed, onRetry }: { fields: string[] | null; failed: boolean; onRetry: () => void }) {
  if (failed) {
    return (
      <div role="alert">
        <p>Could not load jobs. Is the app still running?</p>
        <button type="button" className="btn btn-secondary" onClick={onRetry}>Try again</button>
      </div>
    )
  }
  if (!fields) return null
  if (!fields.length) {
    return (
      <Panel heading="Choose what jobs to look for" body="Pick one or more career fields in Settings and Job Helper will start finding jobs for you.">
        {settingsLink}
      </Panel>
    )
  }
  return (
    <Panel
      heading="No new jobs right now"
      body="Job Helper checks for new jobs in the background and they will show up here. To check straight away, use Check now in Settings."
    >
      {settingsLink}
    </Panel>
  )
}

export function NoMatches({ onClear }: { onClear: () => void }) {
  return (
    <Panel heading="No jobs match these filters" body="Try a different search or pick another career field.">
      <button type="button" className="btn btn-secondary" onClick={onClear}>Clear filters</button>
    </Panel>
  )
}
