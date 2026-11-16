import { useRef, useState } from 'react'
import { addTag } from '../lib/settingsForm.ts'

type Props = {
  id: string
  label: string
  hint: string
  placeholder: string
  addLabel: string
  tags: string[]
  onChange: (tags: string[]) => void
  emptyHint?: string
}

export default function TagInput({ id, label, hint, placeholder, addLabel, tags, onChange, emptyHint }: Props) {
  const [text, setText] = useState('')
  const input = useRef<HTMLInputElement>(null)

  const add = () => {
    onChange(addTag(tags, text))
    setText('')
    input.current?.focus()
  }

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <p id={`${id}-hint`} className="hint">{hint}</p>
      <div className="tag-add">
        <input
          id={id}
          ref={input}
          type="text"
          placeholder={placeholder}
          aria-describedby={`${id}-hint`}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ',') {
              e.preventDefault() // Enter must never submit the form
              add()
            }
          }}
        />
        <button type="button" className="btn btn-secondary" onClick={add}>{addLabel}</button>
      </div>
      {tags.length === 0 && emptyHint && <p className="hint">{emptyHint}</p>}
      {tags.length > 0 && (
        <ul className="tags">
          {tags.map((tag) => (
            <li key={tag} className="tag">
              <span>{tag}</span>
              <button
                type="button"
                aria-label={`Remove ${tag}`}
                onClick={() => {
                  onChange(tags.filter((t) => t !== tag))
                  input.current?.focus()
                }}
              >
                <span aria-hidden="true">✕</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
