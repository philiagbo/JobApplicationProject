import { useEffect, useState } from 'react'
import { request } from '../api.ts'
import type { Job, Settings } from '../api.ts'
import EmptyStates, { NoMatches } from '../components/EmptyStates.tsx'
import FilterBar from '../components/FilterBar.tsx'
import JobList from '../components/JobList.tsx'
import { countLine } from '../lib/jobText.ts'
import { matches } from '../lib/filters.ts'
import { total } from '../lib/jobsFeed.ts'
import type { Feed } from '../lib/jobsFeed.ts'

type Props = {
  feed: Feed
  error: Error | null
  refresh: () => void
  hide: (id: number) => void
  put: (job: Job) => void
  acceptNew: () => void
}

export default function Jobs({ feed, error, refresh, put }: Props) {
  const [limit, setLimit] = useState(50)
  const [fields, setFields] = useState<string[] | null>(null)
  const [fieldsError, setFieldsError] = useState(false)
  const [chips, setChips] = useState<string[]>([])
  const [search, setSearch] = useState('')
  const [settingsTry, setSettingsTry] = useState(0)

  useEffect(() => {
    let live = true
    request<Settings>('GET', '/api/settings')
      .then((s) => {
        if (!live) return
        setFields(s.career_fields)
        setFieldsError(false)
      })
      .catch(() => live && setFieldsError(true))
    return () => {
      live = false
    }
  }, [settingsTry])

  const retry = () => {
    setSettingsTry((n) => n + 1)
    refresh()
  }
  const n = feed.shown.length
  const visible = feed.shown.filter((j) => matches(j, chips, search))
  const filter = (c: string[], q: string) => {
    setChips(c)
    setSearch(q)
    setLimit(50)
  }

  return (
    <>
      <h1 tabIndex={-1}>Jobs</h1>
      {feed.loaded && n > 0 && <p aria-live="polite">{countLine(visible.length, n)}</p>}
      {feed.loaded && n > 0 && <FilterBar fields={fields} chips={chips} search={search} onChips={(c) => filter(c, search)} onSearch={(q) => filter(chips, q)} />}
      {feed.loaded && error && <p role="status">Could not refresh. Showing the last list. Trying again soon.</p>}
      <div aria-busy={!feed.loaded}>
        {!feed.loaded && !error && <p role="status">Loading jobs…</p>}
        {!feed.loaded && error && <EmptyStates fields={null} failed onRetry={retry} />}
        {feed.loaded && total(feed) === 0 && <EmptyStates fields={fields} failed={fieldsError} onRetry={retry} />}
        {feed.loaded && n > 0 && visible.length === 0 && <NoMatches onClear={() => filter([], '')} />}
        {feed.loaded && visible.length > 0 && <JobList jobs={visible} limit={limit} onMore={() => setLimit((l) => l + 50)} onUpdated={put} />}
      </div>
    </>
  )
}
