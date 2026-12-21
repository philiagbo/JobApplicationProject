import { useEffect, useState } from 'react'
import { request } from '../api.ts'
import type { FetchResult, WatcherStatus } from '../api.ts'
import { messageFor } from '../lib/errors.ts'
import { checkLines, sourceName, sourceRow } from '../lib/sources.ts'
import { usePoll } from '../usePoll.ts'

type Props = { dirty: boolean; hasReedKey: boolean; adzunaConnected: boolean; gmailConnected: boolean; onChecked: () => void }

export default function SourceStatus({ dirty, hasReedKey, adzunaConnected, gmailConnected, onChecked }: Props) {
  const watcher = usePoll<WatcherStatus>('/api/watcher', 5000)
  const [now, setNow] = useState(Date.now)
  const [checking, setChecking] = useState(false)
  const [lines, setLines] = useState<string[]>([])
  const [error, setError] = useState('')

  // Same 5 s beat as the poll, so the relative times stay current.
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 5000)
    return () => clearInterval(t)
  }, [])

  const check = async () => {
    setChecking(true)
    setLines([])
    setError('')
    try {
      // No client timeout: a fetch can run for minutes.
      const result = await request<FetchResult>('POST', '/api/fetch')
      setLines(checkLines(result))
      watcher.refresh()
      onChecked()
    } catch (e) {
      setError(messageFor(e, 'Could not check for jobs. Is the app still running? Try again.'))
    } finally {
      // ponytail: no unmount guard, React 19 drops state updates on an unmounted component
      setChecking(false)
    }
  }

  const busy = checking || !!watcher.data?.fetching
  return (
    <section>
      <h2>Job sources</h2>
      {watcher.data?.running === false && <p role="alert" className="msg-bad">Automatic checking is off. Close Job Helper and open it again.</p>}
      {!watcher.data && watcher.error && (
        <div>
          <p>Could not load source status. Is the app still running?</p>
          <button type="button" className="btn btn-secondary" onClick={watcher.refresh}>Try again</button>
        </div>
      )}
      {watcher.data && (
        <ul className="sources">
          {['reed', 'adzuna', 'remotive', 'gmail'].map((key) => {
            const r = sourceRow(key, watcher.data?.sources[key as 'reed'], { hasReedKey, adzunaConnected, gmailConnected }, now)
            return (
              <li key={key}>
                <span className="source-name">{sourceName(key)}</span>
                <span>{r.glyph && <span aria-hidden="true">{r.glyph} </span>}{r.status}</span>
                {r.error && <span className="msg-bad">{r.error}</span>}
                {r.note && <span className="hint">{r.note}</span>}
                {r.when && <span className="hint" title={r.whenIso ? new Date(r.whenIso).toLocaleString() : undefined}>{r.when}</span>}
                {r.found && <span className="hint">{r.found}</span>}
              </li>
            )
          })}
        </ul>
      )}
      <button type="button" className="btn btn-secondary" disabled={busy || dirty} onClick={() => void check()}>
        {busy ? 'Checking…' : 'Check now'}
      </button>
      {dirty && <p className="hint">Save your changes first. Check now uses your saved settings.</p>}
      {lines.length > 0 && (
        <div role="status" className="check-result">
          {lines.map((l) => <p key={l} className={l.startsWith('! ') ? 'msg-bad' : undefined}>{l}</p>)}
        </div>
      )}
      {error && <p role="alert" className="msg-bad">{error}</p>}
    </section>
  )
}
