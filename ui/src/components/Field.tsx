import type { ReactNode } from 'react'

type Props = {
  id: string
  label: string
  hint?: ReactNode
  error?: string
  value: string
  onChange: (value: string) => void
  type?: string
  inputMode?: 'numeric'
  autoComplete?: string
}

// aria-describedby lists only the hint and error that are rendered, so it never points at nothing.
export default function Field({ id, label, hint, error, value, onChange, type = 'text', inputMode, autoComplete }: Props) {
  const described = [hint ? `${id}-hint` : '', error ? `${id}-error` : ''].filter(Boolean).join(' ')
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {hint && <p id={`${id}-hint`} className="hint">{hint}</p>}
      <input
        id={id}
        type={type}
        inputMode={inputMode}
        autoComplete={autoComplete}
        value={value}
        aria-describedby={described || undefined}
        aria-invalid={error ? true : undefined}
        onChange={(e) => onChange(e.target.value)}
      />
      {error && <p id={`${id}-error`} className="msg-bad">{error}</p>}
    </div>
  )
}
