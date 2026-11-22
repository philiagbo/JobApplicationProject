import { useEffect, useMemo, useRef, useState } from 'react'
import type { Job } from './api.ts'
import { acceptNew, applyPoll, badgeText, emptyFeed, hide, put, tabTitle, total } from './lib/jobsFeed.ts'
import Jobs from './pages/Jobs.tsx'
import Profile from './pages/Profile.tsx'
import Queue from './pages/Queue.tsx'
import Settings from './pages/Settings.tsx'
import { onLinkClick, useRoute } from './router.ts'
import { usePoll } from './usePoll.ts'

const PAGES: Record<string, string> = {
  '/': 'Jobs',
  '/queue': 'Apply queue',
  '/dashboard': 'Dashboard',
  '/profile': 'Profile',
  '/settings': 'Settings',
}

function Placeholder({ name, body }: { name: string; body: string }) {
  return (
    <div className="panel">
      <h1 tabIndex={-1}>{name}</h1>
      <p>{body}</p>
      <a className="accent-link" href="/" onClick={onLinkClick}>Go to Jobs</a>
    </div>
  )
}

// App-level so the nav badge and tab title work on every page; plans 02 and 04 pass these to their pages.
function useJobs() {
  const poll = usePoll<Job[]>('/api/jobs?status=new')
  const [feed, setFeed] = useState(emptyFeed)
  const { data } = poll
  useEffect(() => {
    if (data) setFeed((f) => applyPoll(f, data))
  }, [data])
  const actions = useMemo(
    () => ({
      hide: (id: number) => setFeed((f) => hide(f, id)),
      put: (job: Job) => setFeed((f) => put(f, job)),
      acceptNew: () => setFeed((f) => acceptNew(f)),
    }),
    [],
  )
  return { feed, error: poll.error, refresh: poll.refresh, ...actions }
}

export default function App() {
  const jobs = useJobs()
  const { feed } = jobs
  const path = useRoute().replace(/\/+$/, '') || '/'
  const page = PAGES[path]
  const title = page ?? 'Page not found'

  const lastPath = useRef(path)
  useEffect(() => {
    if (lastPath.current === path) return // first load and StrictMode's second mount keep focus where it is
    lastPath.current = path
    document.querySelector<HTMLElement>('main h1')?.focus()
  }, [path])

  useEffect(() => {
    document.title = tabTitle(title, feed.pending.length)
  }, [title, feed.pending.length])

  return (
    <>
      <a className="skip-link" href="#main">Skip to main content</a>
      <header>
        <a className="brand" href="/" onClick={onLinkClick}>Job Helper</a>
        <nav aria-label="Main">
          {Object.entries(PAGES).map(([to, name]) => {
            const n = to === '/' && feed.loaded ? total(feed) : 0
            return (
              <a
                key={to}
                href={to}
                onClick={onLinkClick}
                aria-current={to === path ? 'page' : undefined}
                aria-label={n > 0 ? `Jobs, ${n} new ${n === 1 ? 'job' : 'jobs'}` : undefined}
              >
                {name}
                {n > 0 && <span className="nav-badge" aria-hidden="true">{badgeText(n)}</span>}
              </a>
            )
          })}
        </nav>
      </header>
      <main id="main">
        {path === '/' && <Jobs {...jobs} />}
        {path === '/profile' && <Profile onSaved={jobs.refresh} />}
        {path === '/settings' && <Settings onSaved={jobs.refresh} />}
        {path === '/queue' && <Queue />}
        {path === '/dashboard' && (
          <Placeholder name={title} body="This page is not built yet. It will arrive in a later update." />
        )}
        {!page && <Placeholder name="Page not found" body="That page does not exist." />}
      </main>
    </>
  )
}
