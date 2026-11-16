type Props = {
  fields: string[] | null
  chips: string[]
  search: string
  onChips: (c: string[]) => void
  onSearch: (s: string) => void
}

export default function FilterBar({ fields, chips, search, onChips, onSearch }: Props) {
  const toggle = (f: string) => onChips(chips.includes(f) ? chips.filter((c) => c !== f) : [...chips, f])
  const chip = (label: string, pressed: boolean, onClick: () => void) => (
    <button type="button" key={label} className="chip" aria-pressed={pressed} onClick={onClick}>
      {pressed && <span aria-hidden="true">✓ </span>}
      {label}
    </button>
  )

  return (
    <div className="filter-bar">
      <div className="field">
        <label htmlFor="job-search">Search jobs</label>
        <input id="job-search" type="search" placeholder="Title or company" value={search} onChange={(e) => onSearch(e.target.value)} />
      </div>
      {fields && fields.length > 0 && (
        <div role="group" aria-label="Career fields" className="chips">
          {chip('All jobs', chips.length === 0, () => onChips([]))}
          {fields.map((f) => chip(f, chips.includes(f), () => toggle(f)))}
        </div>
      )}
    </div>
  )
}
