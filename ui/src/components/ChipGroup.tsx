import { useId } from 'react'

type Props = {
  label: string
  all: string
  options: string[]
  selected: string[]
  onChange: (s: string[]) => void
  text?: (option: string) => string
}

// Toggle buttons for a filter; none pressed means everything, shown as the `all` button being pressed.
export default function ChipGroup({ label, all, options, selected, onChange, text = (o) => o }: Props) {
  const chip = (key: string, name: string, pressed: boolean, next: string[]) => (
    <button type="button" key={key} className="chip" aria-pressed={pressed} onClick={() => onChange(next)}>
      {pressed && <span aria-hidden="true">✓ </span>}
      {name}
    </button>
  )
  const id = useId()
  return (
    <div className="chip-group">
      <p id={id} className="chip-label">{label}</p>
      <div role="group" aria-labelledby={id} className="chips">
        {chip('', all, selected.length === 0, [])}
        {options.map((o) => chip(o, text(o), selected.includes(o), selected.includes(o) ? selected.filter((s) => s !== o) : [...selected, o]))}
      </div>
    </div>
  )
}
