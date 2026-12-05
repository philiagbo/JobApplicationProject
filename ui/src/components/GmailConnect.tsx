import { useEffect, useRef, useState } from 'react'
import { request } from '../api.ts'
import type { GmailState } from '../api.ts'
import { messageFor } from '../lib/errors.ts'
import Field from './Field.tsx'

type Props = { gmail: GmailState | null; loadError: boolean; onRetry: () => void; onChange: (g: GmailState) => void }

export default function GmailConnect({ gmail, loadError, onRetry, onChange }: Props) {
  const [address, setAddress] = useState('')
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null)
  const keepRef = useRef<HTMLButtonElement>(null)
  const disconnectRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (confirming) keepRef.current?.focus()
  }, [confirming])

  // The App Password only lives in this component's state for the request: never stored, logged or put in a URL.
  const send = async (method: string, body: unknown, okText: string, failText: string, clear: boolean) => {
    setPending(true)
    setResult(null)
    try {
      const g = await request<GmailState>(method, '/api/gmail', body)
      if (clear) setPassword('')
      setConfirming(false)
      setResult({ ok: true, text: okText })
      onChange(g)
    } catch (e) {
      setResult({ ok: false, text: messageFor(e, failText) })
    } finally {
      setPending(false)
    }
  }
  const connect = () => send('PUT', { address, app_password: password }, 'Gmail connected. Job Helper will start reading your job alerts.', 'Could not connect Gmail. Is the app still running? Try again.', true)
  const disconnect = () => send('DELETE', undefined, 'Gmail disconnected.', 'Could not connect Gmail. Is the app still running? Try again.', false)
  const keep = () => {
    setConfirming(false)
    setTimeout(() => disconnectRef.current?.focus())
  }

  return (
    <section>
      <h2 id="gmail" tabIndex={-1}>Gmail job alerts</h2>
      {!gmail && !loadError && <p role="status">Loading Gmail status…</p>}
      {loadError && !gmail && (
        <div>
          <p>Could not load Gmail status. Is the app still running?</p>
          <button type="button" className="btn btn-secondary" onClick={onRetry}>Try again</button>
        </div>
      )}
      {gmail && !gmail.connected && (
        <form onSubmit={(e) => { e.preventDefault(); void connect() }}>
          <p>Job Helper can read job alert emails from LinkedIn, Indeed, CV-Library and Totaljobs. It only reads; it never sends mail.</p>
          <Field id="gmail-address" label="Gmail address" type="email" autoComplete="email" value={address} onChange={setAddress} />
          <Field
            id="gmail-password"
            label="Google App Password"
            type="password"
            autoComplete="off"
            hint={
              <>
                An App Password is a 16-letter code Google makes for apps. Your normal Gmail password will not work.{' '}
                <a className="accent-link" href="https://support.google.com/accounts/answer/185833" target="_blank" rel="noopener noreferrer">
                  How to make one<span className="visually-hidden"> (opens in a new tab)</span>
                </a>
              </>
            }
            value={password}
            onChange={setPassword}
          />
          <button type="submit" className="btn btn-strong" disabled={pending}>{pending ? 'Connecting…' : 'Connect Gmail'}</button>
        </form>
      )}
      {gmail?.connected && (
        <div className="gmail-connected">
          <p><span aria-hidden="true">✓ </span>Connected as {gmail.address}</p>
          {confirming ? (
            <div>
              <p>Disconnect {gmail.address}? Job Helper will stop reading your job alerts and forget the saved App Password.</p>
              <button type="button" className="btn btn-secondary" disabled={pending} onClick={() => void disconnect()}>Yes, disconnect</button>{' '}
              <button type="button" className="btn btn-text" ref={keepRef} onClick={keep}>Keep connected</button>
            </div>
          ) : (
            <button type="button" className="btn btn-secondary" ref={disconnectRef} onClick={() => setConfirming(true)}>Disconnect Gmail</button>
          )}
        </div>
      )}
      {result && <p role={result.ok ? 'status' : 'alert'} className={result.ok ? 'msg-ok' : 'msg-bad'}>{result.text}</p>}
    </section>
  )
}
