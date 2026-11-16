import { useEffect, useState } from 'react'
import { request } from '../api.ts'
import type { Job, Settings } from '../api.ts'
import EmptyStates from '../components/EmptyStates.tsx'
import JobList from '../components/JobList.tsx'
import { countLine } from '../lib/jobText.ts'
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

export default function Jobs({ feed, error, refresh }: Props) {
  const [limit, setLimit] = useState(50)
  const [fields, setFields] = useState<string[] | null>(null)
  const [fieldsError, setFieldsError] = useState(false)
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

  return (
    <>
      <h1 tabIndex={-1}>Jobs</h1>
      {feed.loaded && n > 0 && <p aria-live="polite">{countLine(n, n)}</p>}
      {feed.loaded && error && <p role="status">Could not refresh. Showing the last list. Trying again soon.</p>}
      <div aria-busy={!feed.loaded}>
        {!feed.loaded && !error && <p role="status">Loading jobs…</p>}
        {!feed.loaded && error && <EmptyStates fields={null} failed onRetry={retry} />}
        {feed.loaded && total(feed) === 0 && <EmptyStates fields={fields} failed={fieldsError} onRetry={retry} />}
        {feed.loaded && n > 0 && <JobList jobs={feed.shown} limit={limit} onMore={() => setLimit((l) => l + 50)} />}
      </div>
    </>
  )
}
