import { useEffect, useState } from 'react'
import { request } from '../api.ts'
import { messageFor } from '../lib/errors.ts'

type Answer = { id: number; question: string; answer: string }
type Result = { ok: boolean; text: string }
type Row = { draft: string; saving?: boolean; result?: Result }

const OFFLINE = 'Is the app still running? Try again.'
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

  const remove = async (a: Answer) => {
    if (!window.confirm(`Delete the saved answer for "${cap(a.question)}"?`)) return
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
          {answers.map((a) => {
            const { draft = '', saving, result } = rows[a.id] ?? {}
            const id = `answer-${a.id}`
            const name = cap(a.question)
            return (
              <li key={a.id} className="question">
                <form onSubmit={(e) => { e.preventDefault(); void save(a) }}>
                  <label htmlFor={id} className="q-text">{name}</label>
                  <input
                    id={id}
                    type="text"
                    autoComplete="off"
                    value={draft}
                    aria-describedby={result ? `${id}-result` : undefined}
                    onChange={(e) => patch(a.id, { draft: e.target.value, result: undefined })}
                  />
                  <div className="answer-actions">
                    <button type="submit" className="btn btn-strong" aria-label={`Save answer: ${name}`} disabled={saving || draft === a.answer}>
                      Save
                    </button>
                    <button type="button" className="btn btn-text" aria-label={`Delete: ${name}`} disabled={saving} onClick={() => void remove(a)}>
                      Delete
                    </button>
                  </div>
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
