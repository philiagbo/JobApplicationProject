import { useState } from 'react'
import { request } from '../api.ts'
import type { Job } from '../api.ts'
import { messageFor } from '../lib/errors.ts'

export default function PasteDescription({ job, onSaved }: { job: Job; onSaved: (job: Job) => void }) {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const id = `paste-${job.id}`

  const close = () => {
    setOpen(false)
    setText('')
    setError('')
  }
  const save = () => {
    setSaving(true)
    setError('')
    request<Job>('PUT', `/api/jobs/${job.id}/description`, { description: text })
      .then((updated) => {
        close()
        setSaved(true)
        onSaved(updated)
      })
      .catch((e) => setError(messageFor(e, 'Could not save the description. Is the app still running? Try again.')))
      .finally(() => setSaving(false))
  }

  return (
    <div className="paste">
      <button
        type="button"
        className="btn btn-text"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => (open ? close() : setOpen(true))}
      >
        Paste description
      </button>
      {saved && !open && <p role="status" className="msg-ok">Description saved. This job has been re-scored.</p>}
      <div id={id} hidden={!open} className="paste-panel">
        <label htmlFor={`${id}-text`}>Job description</label>
        <textarea
          id={`${id}-text`}
          placeholder="Paste the full job description from the listing here"
          value={text}
          readOnly={saving}
          aria-describedby={error ? `${id}-error` : undefined}
          onChange={(e) => setText(e.target.value)}
        />
        {error && <p id={`${id}-error`} role="alert" className="msg-bad">{error}</p>}
        <div className="paste-actions">
          <button type="button" className="btn btn-strong" disabled={saving || !text.trim()} onClick={save}>Save description</button>
          <button type="button" className="btn btn-text" onClick={close}>Discard description</button>
        </div>
      </div>
    </div>
  )
}
