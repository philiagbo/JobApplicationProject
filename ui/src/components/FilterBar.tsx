import { sourceLabel } from '../lib/jobText.ts'

type Props = {
  fields: string[] | null
  chips: string[]
  search: string
  sites: string[]
  siteChips: string[]
  onChips: (c: string[]) => void
  onSearch: (s: string) => void
  onSites: (s: string[]) => void
}

const toggled = (list: string[], v: string) => (list.includes(v) ? list.filter((c) => c !== v) : [...list, v])

export default function FilterBar({ fields, chips, search, sites, siteChips, onChips, onSearch, onSites }: Props) {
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
          {fields.map((f) => chip(f, chips.includes(f), () => onChips(toggled(chips, f))))}
        </div>
      )}
      {sites.length > 1 && (
        <div role="group" aria-label="Job sites" className="chips">
          {chip('All sites', siteChips.length === 0, () => onSites([]))}
          {sites.map((s) => chip(sourceLabel(s), siteChips.includes(s), () => onSites(toggled(siteChips, s))))}
        </div>
      )}
    </div>
  )
}
