import { useEffect, useRef, useState } from 'react'
import type { ClipboardEvent } from 'react'
import { request } from '../api.ts'
import type { AdzunaState } from '../api.ts'
import { connectedLine, splitPaste } from '../lib/adzuna.ts'
import { messageFor } from '../lib/errors.ts'
import CompanyPicker from './CompanyPicker.tsx'
import Field from './Field.tsx'

// One panel for Setup and Settings. It loads its own state; onChange tells the page when "connected" is known or changes.
export default function AdzunaConnect({ onChange }: { onChange?: (connected: boolean) => void }) {
  const [connected, setConnected] = useState<boolean | null>(null)
  const [loadError, setLoadError] = useState(false)
  const [retry, setRetry] = useState(0)
  const [id, setId] = useState('')
  const [key, setKey] = useState('')
  const [pending, setPending] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [line, setLine] = useState('')
  const [error, setError] = useState('')
  const statusRef = useRef<HTMLParagraphElement>(null)
  const keepRef = useRef<HTMLButtonElement>(null)
  const disconnectRef = useRef<HTMLButtonElement>(null)
  const focusNext = useRef<'status' | 'id' | null>(null)
  const notify = useRef(onChange) // the load below must not rerun when the page passes a new function
  useEffect(() => {
    notify.current = onChange
  })

  const apply = (c: boolean) => {
    setConnected(c)
    notify.current?.(c)
  }

  useEffect(() => {
    let live = true
    request<AdzunaState>('GET', '/api/adzuna')
      .then((a) => {
        if (!live) return
        setLoadError(false)
        setConnected(a.connected)
        notify.current?.(a.connected)
      })
      .catch(() => live && setLoadError(true))
    return () => {
      live = false
    }
  }, [retry])

  useEffect(() => {
    if (confirming) keepRef.current?.focus()
  }, [confirming])

  // The panel replaces the form, so the focused button disappears: put focus where the person's next step is.
  useEffect(() => {
    if (focusNext.current === 'status') statusRef.current?.focus()
    else if (focusNext.current === 'id') document.getElementById('adzuna-id')?.focus()
    focusNext.current = null
  }, [connected])

  // The ID and key live in this state only until the request answers: never stored, logged or put in a URL.
  const connect = async () => {
    setPending(true)
    setError('')
    try {
      const r = await request<AdzunaState>('PUT', '/api/adzuna', { app_id: id, app_key: key })
      setId('')
      setKey('')
      setLine(connectedLine({ jobs: r.jobs ?? 0, field: r.field ?? '', location: r.location ?? '' }))
      focusNext.current = 'status'
      apply(true)
    } catch (e) {
      setError(messageFor(e, 'Could not connect Adzuna. Is the app still running? Try again.'))
    } finally {
      setPending(false)
    }
  }

  const disconnect = async () => {
    setPending(true)
    setError('')
    try {
      await request('DELETE', '/api/adzuna')
      setLine('Adzuna disconnected.')
      setConfirming(false)
      focusNext.current = 'id'
      apply(false)
    } catch (e) {
      setError(messageFor(e, 'Could not disconnect Adzuna. Is the app still running? Try again.'))
    } finally {
      setPending(false)
    }
  }

  const keep = () => {
    setConfirming(false)
    setTimeout(() => disconnectRef.current?.focus())
  }

  // Text that holds the ID, the key or both is sorted into the right boxes, wherever it was pasted. Any other paste is left alone.
  const paste = (e: ClipboardEvent<HTMLFormElement>) => {
    const found = splitPaste(e.clipboardData.getData('text'))
    if (!found.id && !found.key) return
    e.preventDefault()
    if (found.id) setId(found.id)
    if (found.key) setKey(found.key)
  }

  const status = connected === null ? (loadError ? '' : 'Loading Adzuna status…') : line || (connected ? 'Adzuna connected.' : '')
  return (
    <div className="adzuna-connect">
      <p role="status" tabIndex={-1} ref={statusRef} className={connected ? 'msg-ok' : undefined}>
        {connected && status && <span aria-hidden="true">✓ </span>}
        {status}
      </p>
      {loadError && connected === null && (
        <div>
          <p>Could not load Adzuna status. Is the app still running?</p>
          <button type="button" className="btn btn-secondary" onClick={() => setRetry((n) => n + 1)}>Try again</button>
        </div>
      )}
      {connected === false && (
        <form onPaste={paste} onSubmit={(e) => { e.preventDefault(); void connect() }}>
          <Field id="adzuna-id" label="Application ID" autoComplete="off" value={id} onChange={setId} />
          <Field id="adzuna-key" label="Application Key" autoComplete="off" value={key} onChange={setKey} />
          <button type="submit" className="btn btn-strong" disabled={pending}>{pending ? 'Connecting…' : 'Connect Adzuna'}</button>
        </form>
      )}
      {connected && <CompanyPicker />}
      {connected &&
        (confirming ? (
          <div>
            <p>Disconnect Adzuna? Job Helper will stop searching it and forget the saved ID and key. Jobs already found stay.</p>
            <button type="button" className="btn btn-secondary" disabled={pending} onClick={() => void disconnect()}>Yes, disconnect</button>{' '}
            <button type="button" className="btn btn-text" ref={keepRef} onClick={keep}>Keep connected</button>
          </div>
        ) : (
          <button type="button" className="btn btn-secondary" ref={disconnectRef} onClick={() => setConfirming(true)}>Disconnect Adzuna</button>
        ))}
      {error && <p role="alert" className="msg-bad">{error}</p>}
    </div>
  )
}
