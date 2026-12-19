import { sourceLabel } from '../lib/jobText.ts'
import ChipGroup from './ChipGroup.tsx'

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

export default function FilterBar({ fields, chips, search, sites, siteChips, onChips, onSearch, onSites }: Props) {
  return (
    <div className="filter-bar">
      <div className="field">
        <label htmlFor="job-search">Search jobs</label>
        <input id="job-search" type="search" placeholder="Title or company" value={search} onChange={(e) => onSearch(e.target.value)} />
      </div>
      {fields && fields.length > 0 && <ChipGroup label="Career fields" all="All jobs" options={fields} selected={chips} onChange={onChips} />}
      {sites.length > 1 && <ChipGroup label="Job sites" all="All sites" options={sites} selected={siteChips} onChange={onSites} text={sourceLabel} />}
    </div>
  )
}
