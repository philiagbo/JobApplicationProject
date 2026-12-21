import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { request } from '../api.ts'
import type { CompanySuggestion, Settings } from '../api.ts'
import { messageFor } from '../lib/errors.ts'
import { isDirty } from '../lib/settingsForm.ts'

const MAX = 10 // the same limit as the server's
const MAX_CHARS = 80
const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase()

// Companies to watch. Every change saves by itself: the page sends only watched_companies, and the server holds the real list.
export default function CompanyPicker() {
  const [watched, setWatched] = useState<string[] | null>(null)
  const [loadError, setLoadError] = useState(false)
  const [retry, setRetry] = useState(0)
  const [suggestions, setSuggestions] = useState<CompanySuggestion[] | null>(null)
  const [suggestError, setSuggestError] = useState('')
  const [text, setText] = useState('')
  const [checking, setChecking] = useState(false)
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [nameError, setNameError] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const statusRef = useRef<HTMLParagraphElement>(null)
  const latest = useRef<string[]>([]) // what the page shows
  const good = useRef<string[]>([]) // what the server last accepted
  const tail = useRef<Promise<void>>(Promise.resolve()) // saves go one after another, so the server ends with the last list
  const focus = useRef('') // a selector, or 'input', to focus once the page has changed

  useEffect(() => {
    let live = true
    request<Settings>('GET', '/api/settings')
      .then((s) => {
        if (!live) return
        latest.current = good.current = s.watched_companies
        setWatched(s.watched_companies)
        setLoadError(false)
      })
      .catch(() => live && setLoadError(true))
    return () => {
      live = false
    }
  }, [retry])

  useEffect(() => {
    let live = true
    request<{ companies: CompanySuggestion[] }>('GET', '/api/adzuna/companies')
      .then((r) => live && setSuggestions(r.companies))
      .catch((e) => live && setSuggestError(messageFor(e, 'Could not load suggestions. Is the app still running?')))
    return () => {
      live = false
    }
  }, [])

  // A button that was clicked is gone (or disabled) once the list changes, so put focus where the next step is.
  useEffect(() => {
    if (!focus.current) return
    const el = focus.current === 'input' ? input.current : root.current?.querySelector<HTMLElement>(focus.current)
    const target = !el || (el as HTMLButtonElement).disabled ? (input.current?.disabled ? statusRef.current : input.current) : el
    target?.focus()
    focus.current = ''
  })

  const change = (next: string[], said: string) => {
    latest.current = next
    setWatched(next)
    setNote(said)
    setError('')
    setNameError(false)
    tail.current = tail.current.then(async () => {
      const list = latest.current // the newest list, so quick clicks save once or twice, never out of order
      if (!isDirty(list, good.current)) return
      try {
        await request('PUT', '/api/settings', { watched_companies: list })
        good.current = list
      } catch (e) {
        latest.current = good.current
        setWatched(good.current)
        setNote('')
        setError(`${messageFor(e, 'Could not save. Is the app still running?').replace(/\.$/, '')}. The list is back as it was.`)
      }
    })
  }

  const added = (list: string[], name: string) => `Now watching ${name}.${list.length >= MAX ? ' You can watch up to 10 companies.' : ''}`

  const pick = (name: string, i: number, left: number) => {
    const list = [...(watched ?? []), name]
    focus.current = left <= 1 || list.length >= MAX ? 'input' : `[data-pick="${Math.min(i, left - 2)}"]`
    change(list, added(list, name))
  }

  const drop = (name: string, i: number) => {
    const list = (watched ?? []).filter((w) => w !== name)
    focus.current = list.length ? `[data-drop="${Math.min(i, list.length - 1)}"]` : 'input'
    change(list, `Stopped watching ${name}.`)
  }

  const add = async (e: FormEvent) => {
    e.preventDefault()
    const name = text.trim()
    if (!name || checking || !watched) return
    if (watched.some((w) => same(w, name))) {
      setNote(`${name} is already on your list.`)
      setText('')
      return
    }
    setChecking(true)
    setError('')
    setNameError(false)
    setNote('Checking with Adzuna…')
    try {
      const r = await request<CompanySuggestion>('GET', `/api/adzuna/companies?name=${encodeURIComponent(name)}`)
      setText('')
      focus.current = 'input'
      change([...latest.current, r.name], added([...latest.current, r.name], r.name))
    } catch (err) {
      setNote('')
      setError(messageFor(err, 'Could not check that name with Adzuna. Is the app still running? Try again.'))
      setNameError(true)
    } finally {
      setChecking(false)
    }
  }

  const full = (watched?.length ?? 0) >= MAX
  const visible = (suggestions ?? []).filter((s) => !(watched ?? []).some((w) => same(w, s.name)))
  return (
    <div className="company-picker" role="group" aria-label="Companies to watch" ref={root}>
      {loadError && watched === null ? (
        <div>
          <p>Could not load your companies. Is the app still running?</p>
          <button type="button" className="btn btn-secondary" onClick={() => setRetry((n) => n + 1)}>Try again</button>
        </div>
      ) : (
        <>
          <p>Want jobs from particular companies? Click any to watch them. Job Helper still searches every company either way.</p>
          {suggestions === null && !suggestError && <p className="hint">Looking up who is hiring…</p>}
          {suggestError && <p className="hint">{suggestError} You can still type a company below.</p>}
          {suggestions !== null && suggestions.length === 0 && <p className="hint">No suggestions right now. You can type a company name below.</p>}
          {visible.length > 0 && (
            <div>
              <p id="company-hiring">Hiring for your career fields:</p>
              <ul className="tags" aria-labelledby="company-hiring">
                {visible.map((s, i) => (
                  <li key={s.name} className="tag tag-pick">
                    <button type="button" data-pick={i} disabled={full || watched === null} onClick={() => pick(s.name, i, visible.length)}>
                      <span aria-hidden="true">+ </span>
                      <span className="visually-hidden">Watch </span>
                      {s.name} · {s.count.toLocaleString('en-GB')}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <form onSubmit={(e) => void add(e)}>
            <div className="field">
              <label htmlFor="company-name">
                Someone else?<span className="visually-hidden"> Company name</span>
              </label>
              <div className="tag-add">
                <input
                  id="company-name"
                  ref={input}
                  type="text"
                  placeholder="Company name"
                  autoComplete="off"
                  maxLength={MAX_CHARS}
                  value={text}
                  disabled={full || watched === null}
                  aria-describedby={nameError ? 'company-error' : full ? 'company-full' : undefined}
                  aria-invalid={nameError ? true : undefined}
                  onChange={(e) => setText(e.target.value)}
                />
                <button type="submit" className="btn btn-secondary" aria-label="Add company" disabled={full || watched === null}>Add</button>
              </div>
            </div>
          </form>
          <p role="status" tabIndex={-1} ref={statusRef} className="hint">{note}</p>
          {error && <p id="company-error" role="alert" className="msg-bad">{error}</p>}
          {full && <p id="company-full" className="hint">You can watch up to 10 companies.</p>}
          {watched !== null && watched.length > 0 && (
            <div>
              <p id="company-watching">Watching:</p>
              <ul className="tags" aria-labelledby="company-watching">
                {watched.map((name, i) => (
                  <li key={name} className="tag">
                    <span>{name}</span>
                    <button type="button" data-drop={i} aria-label={`Stop watching ${name}`} onClick={() => drop(name, i)}>
                      <span aria-hidden="true">✕</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </div>
  )
}
