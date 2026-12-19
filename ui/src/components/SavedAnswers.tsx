import { useEffect, useRef, useState } from 'react'
import { request } from '../api.ts'
import { messageFor } from '../lib/errors.ts'

type Answer = { id: number; question: string; answer: string; yes_no: boolean }
type Result = { ok: boolean; text: string }
type Row = { draft: string; saving?: boolean; result?: Result }

const OFFLINE = 'Is the app still running? Try again.'
// The four address answers are stored under these questions (db.SEED_QUESTIONS) and shown as one group.
const ADDRESS: [string, string, string][] = [
  ['address line 1', 'Address line 1', 'address-line1'],
  ['address line 2', 'Address line 2 (optional)', 'address-line2'],
  ['city or town', 'City or town', 'address-level2'],
  ['postcode', 'Postcode', 'postal-code'],
]
const YES_NO: [string, string][] = [['Yes', 'Yes'], ['No', 'No'], ['', 'Ask me on the form']]
const cap = (t: string) => t.charAt(0).toUpperCase() + t.slice(1) // questions are stored lowercased

// Each answer saves on its own, so editing one never sends or clears the others' unsaved drafts.
export default function SavedAnswers({ onSaved }: { onSaved: () => void }) {
  const [answers, setAnswers] = useState<Answer[] | null>(null)
  const [rows, setRows] = useState<Record<number, Row>>({})
  const [loadError, setLoadError] = useState(false)
  const [retry, setRetry] = useState(0)
  const [newQ, setNewQ] = useState('')
  const [newA, setNewA] = useState('')
  const [adding, setAdding] = useState(false)
  const [addResult, setAddResult] = useState<Result | null>(null)
  const [confirming, setConfirming] = useState<number | null>(null)
  const restore = useRef<number | null>(null)
  const [addr, setAddr] = useState<{ saving?: boolean; result?: Result }>({})

  useEffect(() => {
    const ctrl = new AbortController()
    request<Answer[]>('GET', '/api/answers', undefined, ctrl.signal)
      .then((list) => {
        setAnswers(list)
        setRows(Object.fromEntries(list.map((a) => [a.id, { draft: a.answer }])))
        setLoadError(false)
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setLoadError(true)
      })
    return () => ctrl.abort()
  }, [retry])

  // Keeping the answer puts focus back on its Delete button once that has rendered again.
  useEffect(() => {
    if (confirming !== null || restore.current === null) return
    document.getElementById(`delete-${restore.current}`)?.focus()
    restore.current = null
  }, [confirming])
  const keep = (a: Answer) => {
    restore.current = a.id
    setConfirming(null)
  }

  const patch = (id: number, p: Partial<Row>) => setRows((all) => ({ ...all, [id]: { ...all[id], ...p } }))
  const stored = (a: Answer) => {
    setAnswers((list) => (list ? (list.some((x) => x.id === a.id) ? list.map((x) => (x.id === a.id ? a : x)) : [...list, a]) : list))
    setRows((all) => ({ ...all, [a.id]: { draft: a.answer } }))
  }

  const save = async (a: Answer) => {
    patch(a.id, { saving: true, result: undefined })
    try {
      const row = await request<Answer>('PUT', `/api/answers/${a.id}`, { answer: rows[a.id].draft })
      stored(row)
      patch(row.id, { result: { ok: true, text: 'Answer saved.' } })
      onSaved()
    } catch (e) {
      patch(a.id, { saving: false, result: { ok: false, text: messageFor(e, `Could not save your answer. ${OFFLINE}`) } })
    }
  }

  // Only the changed fields are sent; one that fails keeps its draft and the others still save.
  const saveAddress = async (parts: [Answer, string, string][]) => {
    setAddr({ saving: true })
    const failed: string[] = []
    let note = ''
    for (const [a, label] of parts) {
      if (rows[a.id].draft === a.answer) continue
      try {
        stored(await request<Answer>('PUT', `/api/answers/${a.id}`, { answer: rows[a.id].draft }))
      } catch (e) {
        failed.push(label.replace(' (optional)', ''))
        note = messageFor(e, OFFLINE)
      }
    }
    setAddr({ result: failed.length ? { ok: false, text: `Could not save ${failed.join(', ')}. ${note}` } : { ok: true, text: 'Address saved.' } })
    if (failed.length < parts.length) onSaved()
  }

  const remove = async (a: Answer) => {
    setConfirming(null)
    patch(a.id, { saving: true, result: undefined })
    try {
      await request('DELETE', `/api/answers/${a.id}`)
    } catch (e) {
      patch(a.id, { saving: false, result: { ok: false, text: messageFor(e, `Could not delete this answer. ${OFFLINE}`) } })
      return
    }
    document.getElementById('saved-answers')?.focus() // the row and its button are about to go
    setAnswers((list) => list && list.filter((x) => x.id !== a.id))
    onSaved()
  }

  const add = async () => {
    setAdding(true)
    setAddResult(null)
    try {
      // An existing question is updated in place (200), so adding never makes a duplicate.
      const row = await request<Answer>('POST', '/api/answers', { question: newQ, answer: newA })
      stored(row)
      setNewQ('')
      setNewA('')
      setAddResult({ ok: true, text: `Saved: ${cap(row.question)}` })
      onSaved()
    } catch (e) {
      setAddResult({ ok: false, text: messageFor(e, `Could not add this answer. ${OFFLINE}`) })
    } finally {
      setAdding(false)
    }
  }

  return (
    <section className="saved-answers">
      <h2 id="saved-answers" tabIndex={-1}>Saved answers</h2>
      <p className="hint">Job Helper uses these to answer questions on application forms. Leave an answer empty and the form asks you instead.</p>
      {!answers && !loadError && <p role="status">Loading your saved answers…</p>}
      {loadError && (
        <div className="panel">
          <p>Could not load your saved answers. Is the app still running?</p>
          <button type="button" className="btn btn-secondary" onClick={() => setRetry((n) => n + 1)}>Try again</button>
        </div>
      )}
      {answers && (
        <ul className="queue-list">
          {(() => {
            const parts = ADDRESS.flatMap(([q, label, auto]) => {
              const a = answers.find((x) => x.question === q)
              return a ? [[a, label, auto] as [Answer, string, string]] : []
            })
            if (parts.length === 0) return null
            const changed = parts.some(([a]) => (rows[a.id]?.draft ?? a.answer) !== a.answer)
            return (
              <li className="question">
                <form onSubmit={(e) => { e.preventDefault(); void saveAddress(parts) }}>
                  <fieldset className="choices" aria-describedby={addr.result ? 'address-result' : undefined}>
                    <legend>Your address</legend>
                    {parts.map(([a, label, auto]) => (
                      <div className="field" key={a.id}>
                        <label htmlFor={`answer-${a.id}`}>{label}</label>
                        <input
                          id={`answer-${a.id}`}
                          type="text"
                          autoComplete={auto}
                          value={rows[a.id]?.draft ?? a.answer}
                          onChange={(e) => { patch(a.id, { draft: e.target.value }); setAddr({}) }}
                        />
                      </div>
                    ))}
                  </fieldset>
                  <div className="answer-actions">
                    <button type="submit" className="btn btn-strong" aria-label="Save answer: Your address" disabled={addr.saving || !changed}>Save</button>
                  </div>
                  {addr.result && <p id="address-result" role={addr.result.ok ? 'status' : 'alert'} className={addr.result.ok ? 'msg-ok' : 'msg-bad'}>{addr.result.text}</p>}
                </form>
              </li>
            )
          })()}
          {answers.filter((a) => !ADDRESS.some(([q]) => q === a.question)).map((a) => {
            const { draft = '', saving, result } = rows[a.id] ?? {}
            const id = `answer-${a.id}`
            const name = cap(a.question)
            return (
              <li key={a.id} className="question">
                <form onSubmit={(e) => { e.preventDefault(); void save(a) }}>
                  {a.yes_no ? (
                    <fieldset className="choices" aria-describedby={result ? `${id}-result` : undefined}>
                      <legend>{name}</legend>
                      {YES_NO.map(([value, text], i) => (
                        <label key={text} className="choice">
                          <input
                            type="radio"
                            id={i === 0 ? id : undefined}
                            name={id}
                            checked={draft.trim().toLowerCase() === value.toLowerCase()}
                            onChange={() => patch(a.id, { draft: value, result: undefined })}
                          />
                          <span>{text}</span>
                        </label>
                      ))}
                      {!['', 'yes', 'no'].includes(draft.trim().toLowerCase()) && (
                        <p className="hint">Your saved answer: {draft}. Choose Yes or No to replace it.</p>
                      )}
                    </fieldset>
                  ) : (
                    <>
                      <label htmlFor={id} className="q-text">{name}</label>
                      <input
                        id={id}
                        type="text"
                        autoComplete="off"
                        value={draft}
                        aria-describedby={result ? `${id}-result` : undefined}
                        onChange={(e) => patch(a.id, { draft: e.target.value, result: undefined })}
                      />
                    </>
                  )}
                  {/* not window.confirm: in Job Helper's own window the autofill connection dismisses it unseen */}
                  {confirming === a.id ? (
                    <div onKeyDown={(e) => { if (e.key === 'Escape') keep(a) }}>
                      <p>{`Delete the saved answer for "${name}"?`}</p>
                      <div className="answer-actions">
                        <button type="button" className="btn btn-secondary" onClick={() => void remove(a)}>Yes, delete it</button>
                        <button type="button" className="btn btn-text" autoFocus onClick={() => keep(a)}>Keep it</button>
                      </div>
                    </div>
                  ) : (
                    <div className="answer-actions">
                      <button type="submit" className="btn btn-strong" aria-label={`Save answer: ${name}`} disabled={saving || draft === a.answer}>
                        Save
                      </button>
                      <button type="button" id={`delete-${a.id}`} className="btn btn-text" aria-label={`Delete: ${name}`} disabled={saving} onClick={() => setConfirming(a.id)}>
                        Delete
                      </button>
                    </div>
                  )}
                  {result && <p id={`${id}-result`} role={result.ok ? 'status' : 'alert'} className={result.ok ? 'msg-ok' : 'msg-bad'}>{result.text}</p>}
                </form>
              </li>
            )
          })}
        </ul>
      )}
      {answers && (
        <form className="answer-add" onSubmit={(e) => { e.preventDefault(); void add() }}>
          <h3>Add a question</h3>
          <div className="field">
            <label htmlFor="new-question">Question</label>
            <input id="new-question" type="text" autoComplete="off" value={newQ} onChange={(e) => { setNewQ(e.target.value); setAddResult(null) }} />
          </div>
          <div className="field">
            <label htmlFor="new-answer">Your answer</label>
            <input id="new-answer" type="text" autoComplete="off" value={newA} onChange={(e) => { setNewA(e.target.value); setAddResult(null) }} />
          </div>
          <button type="submit" className="btn btn-strong" disabled={adding || !newQ.trim() || !newA.trim()}>
            {adding ? 'Adding…' : 'Add answer'}
          </button>
          {addResult && <p role={addResult.ok ? 'status' : 'alert'} className={addResult.ok ? 'msg-ok' : 'msg-bad'}>{addResult.text}</p>}
        </form>
      )}
    </section>
  )
}
