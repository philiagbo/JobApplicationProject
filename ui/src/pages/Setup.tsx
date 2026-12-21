import { useState } from 'react'
import { request } from '../api.ts'
import type { SetupState } from '../api.ts'
import SetupStep, { Ext } from '../components/SetupStep.tsx'
import { messageFor } from '../lib/errors.ts'
import { allDone, firstOpenId, introText, progressLine } from '../lib/setup.ts'
import { onLinkClick } from '../router.ts'

type Props = { setup: { data?: SetupState; error: Error | null; refresh: () => void } }

const SKIP_HINT = 'Skipping stops this page opening by itself. The Setup link still shows what is left.'

export default function Setup({ setup }: Props) {
  const { data, error, refresh } = setup
  // The open row is decided once, from the first response, so a poll never opens or closes a row the person touched.
  const [firstOpen, setFirstOpen] = useState(data ? firstOpenId(data) : undefined)
  if (firstOpen === undefined && data) setFirstOpen(firstOpenId(data))
  const [pending, setPending] = useState(false)
  const [skipped, setSkipped] = useState(false) // this visit skipped, so the "skipped earlier" hint stays out of the way
  const [skipError, setSkipError] = useState('')

  const skip = async () => {
    if (pending) return
    setPending(true)
    setSkipError('')
    try {
      await request('POST', '/api/setup/skip')
      setSkipped(true)
      refresh()
    } catch (e) {
      setSkipError(messageFor(e, 'Could not skip setup. Is the app still running? Try again.'))
    } finally {
      setPending(false)
    }
  }

  const required = !!data?.steps.some((st) => st.required && !st.done)
  const done = !!data && allDone(data)
  return (
    <div className="panel">
      <h1 tabIndex={-1}>Setup</h1>
      {data && !data.browser_found && (
        <div className="notice-bad" role="alert">
          <h2>
            <span aria-hidden="true">⚠ </span>Job Helper cannot find Edge or Chrome
          </h2>
          <p>Job Helper uses Microsoft Edge or Google Chrome to open applications and fill them in. Install one of them, then reload this page.</p>
          <Ext href="https://www.microsoft.com/edge/download">Download Microsoft Edge</Ext>
          <Ext href="https://www.google.com/chrome/">Or download Google Chrome</Ext>
        </div>
      )}
      {data && error && <p role="status">Could not refresh. Showing the last list. Trying again soon.</p>}
      {!data && !error && <p role="status" aria-busy="true">Loading your setup steps…</p>}
      {!data && error && (
        <div role="alert">
          <p>Could not load your setup steps. Is the app still running?</p>
          <button type="button" className="btn btn-secondary" onClick={refresh}>Try loading again</button>
        </div>
      )}
      {data && done && (
        <div className="empty-panel">
          <h2>Everything is set up</h2>
          <p>Job Helper is ready. New jobs will show up on the Jobs page.</p>
          <a className="accent-link" href="/" onClick={onLinkClick}>Go to Jobs</a>
        </div>
      )}
      {data && !done && <p className="setup-intro">{introText(data)}</p>}
      {data && <p role="status">{progressLine(data)}</p>}
      {data && !required && !done && <a className="accent-link" href="/" onClick={onLinkClick}>Go to Jobs</a>}
      {data && required && !data.skipped && !skipped && (
        <div className="setup-skip">
          <button type="button" className="btn btn-text" aria-describedby="skip-hint" disabled={pending} onClick={() => void skip()}>
            {pending ? 'Skipping…' : 'Skip for now'}
          </button>
          <p id="skip-hint" className="hint">{SKIP_HINT}</p>
          {skipError && <p role="alert" className="msg-bad">{skipError}</p>}
        </div>
      )}
      {skipped && <p role="status">Setup skipped. Job Helper will open on Jobs from now on. The Setup link is still here when you want it.</p>}
      {data && required && data.skipped && !skipped && <p className="hint">You skipped setup earlier. The steps are still here when you want them.</p>}
      {data && (
        <ol className="steps">
          {data.steps.map((st, i) => (
            <SetupStep key={st.id} step={st} setup={data} n={i + 1} open={st.id === firstOpen} onRefresh={refresh} />
          ))}
        </ol>
      )}
    </div>
  )
}
