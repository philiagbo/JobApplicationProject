import { useState } from 'react'
import { request } from '../api.ts'
import type { Settings } from '../api.ts'
import { messageFor } from '../lib/errors.ts'

const HINT =
  'Job Helper pastes this letter into applications that ask for a cover letter. Words in curly brackets are filled in for each job. You can use {name}, {email}, {phone}, {job_title}, {company}, {top_skills} and {date}.'

// Its own save: "Save details" never sends the letter. The standard letter shown on a fresh install can be saved as it is (D-30).
export default function CoverLetter({ saved, standard, onSaved }: { saved: string; standard: string; onSaved: () => void }) {
  const [stored, setStored] = useState(saved)
  const [text, setText] = useState(saved || standard)
  const [pending, setPending] = useState(false)
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null)

  const save = async () => {
    setPending(true)
    setResult(null)
    try {
      const s = await request<Settings>('PUT', '/api/settings', { cover_letter_template: text })
      setStored(s.cover_letter_template)
      setText(s.cover_letter_template)
      setResult({ ok: true, text: 'Cover letter saved.' })
      onSaved()
    } catch (e) {
      setResult({ ok: false, text: messageFor(e, 'Could not save your cover letter. Is the app still running? Try again.') })
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="cover-letter">
      <h2 id="cover-letter" tabIndex={-1}>Cover letter</h2>
      <p id="cover-letter-hint" className="hint">{HINT}</p>
      <div className="field">
        <label htmlFor="cover-letter-text">Your cover letter</label>
        <textarea
          id="cover-letter-text"
          value={text}
          aria-describedby={text ? 'cover-letter-hint' : 'cover-letter-hint cover-letter-empty'}
          onChange={(e) => { setText(e.target.value); setResult(null) }}
        />
        {!text && <p id="cover-letter-empty" className="hint">Leave it empty to use the standard letter.</p>}
      </div>
      <button type="button" className="btn btn-strong" disabled={pending || text === stored} onClick={() => void save()}>
        {pending ? 'Saving…' : 'Save cover letter'}
      </button>
      {result && <p role={result.ok ? 'status' : 'alert'} className={result.ok ? 'msg-ok' : 'msg-bad'}>{result.text}</p>}
    </section>
  )
}
