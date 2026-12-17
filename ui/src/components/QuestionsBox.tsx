import { useState } from 'react'
import { request } from '../api.ts'
import { messageFor } from '../lib/errors.ts'
import { choiceMode, displayQuestion, timesAsked } from '../lib/queue.ts'
import type { Question } from '../lib/queue.ts'

type Item = { draft?: string; error?: string; saving?: boolean }
const PAGE = 5
const QUEUE_HEADING = 'Questions to answer'
const QUEUE_HINT = 'Application forms asked these and Job Helper had no saved answer. Answer once and it fills every open form that asks, and uses your answer next time.'

// Questions the open forms asked. A draft is kept by question text, so a poll never clears or remounts it.
export default function QuestionsBox({ questions, onSaved, heading = QUEUE_HEADING, hint = QUEUE_HINT }: { questions: Question[]; onSaved: (question: string) => void; heading?: string; hint?: string }) {
  const [items, setItems] = useState<Record<string, Item>>({})
  const [hidden, setHidden] = useState<Set<string>>(new Set()) // saved, until the refreshed list arrives
  const [shown, setShown] = useState(PAGE)
  const [seen, setSeen] = useState(questions)
  if (seen !== questions) {
    setSeen(questions) // a fresh list is newer than the local hide; a question that left drops its draft
    setHidden(new Set())
    setItems((all) => Object.fromEntries(Object.entries(all).filter(([k]) => questions.some((q) => q.question === k))))
  }
  const patch = (k: string, p: Item) => setItems((all) => ({ ...all, [k]: { ...all[k], ...p } }))

  const open = questions.filter((q) => !hidden.has(q.question))
  if (open.length === 0) return null
  const id = (q: Question) => `qa-${questions.indexOf(q)}`

  const save = async (q: Question, value: string) => {
    if (items[q.question]?.saving) return
    patch(q.question, { error: '', saving: true })
    try {
      await request('POST', '/api/questions', { question: q.question, answer: value }) // the key exactly as the API returned it
    } catch (e) {
      patch(q.question, { error: messageFor(e, 'Could not save your answer. Is the app still running? Try again.'), saving: false })
      return
    }
    const vis = open.slice(0, shown)
    const at = vis.indexOf(q)
    const next = vis[at + 1] ?? vis[at - 1]
    ;(next ? document.getElementById(id(next)) : document.querySelector<HTMLElement>('main h1'))?.focus() // before the block is hidden
    setItems((all) => Object.fromEntries(Object.entries(all).filter(([k]) => k !== q.question)))
    setHidden((h) => new Set(h).add(q.question))
    onSaved(q.question)
  }

  return (
    <section>
      <h2 id="questions" tabIndex={-1}>{heading} ({open.length})</h2>
      <p className="hint">{hint}</p>
      <ul className="queue-list">
        {open.slice(0, shown).map((q) => {
          const { draft = '', error, saving } = items[q.question] ?? {}
          const mode = choiceMode(q.options)
          const options = q.options ?? []
          const value = mode === 'text' ? draft.trim() : options.includes(draft) ? draft : ''
          const name = displayQuestion(q)
          const cid = id(q)
          const eid = `${cid}-error`
          const set = (v: string) => patch(q.question, { draft: v })
          return (
            <li key={q.question} className="question">
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  if (value) save(q, value)
                }}
              >
                {mode === 'radio' ? (
                  <fieldset className="choices" aria-describedby={error ? eid : undefined}>
                    <legend>{name}</legend>
                    <p className="hint">{timesAsked(q.times_seen)}</p>
                    {options.map((o, i) => (
                      <label key={o} className="choice">
                        <input type="radio" id={i === 0 ? cid : undefined} name={q.question} checked={draft === o} onChange={() => set(o)} />
                        <span>{o}</span>
                      </label>
                    ))}
                  </fieldset>
                ) : (
                  <>
                    <label htmlFor={cid} className="q-text">{name}</label>
                    <p className="hint">{timesAsked(q.times_seen)}</p>
                    {mode === 'select' ? (
                      <select id={cid} value={value} aria-describedby={error ? eid : undefined} onChange={(e) => set(e.target.value)}>
                        <option value="" disabled>Choose an answer</option>
                        {options.map((o) => (
                          <option key={o} value={o}>{o}</option>
                        ))}
                      </select>
                    ) : (
                      <input id={cid} type="text" autoComplete="off" value={draft} aria-describedby={error ? eid : undefined} onChange={(e) => set(e.target.value)} />
                    )}
                  </>
                )}
                {error && <p id={eid} className="msg-bad" role="alert">{error}</p>}
                <button type="submit" className="btn btn-strong" aria-label={saving ? undefined : `Save answer: ${name}`} disabled={!value || saving}>
                  {saving ? 'Saving…' : 'Save answer'}
                </button>
              </form>
            </li>
          )
        })}
      </ul>
      {open.length > shown && (
        <button type="button" className="btn btn-secondary" onClick={() => setShown(shown + PAGE)}>Show 5 more questions</button>
      )}
    </section>
  )
}
