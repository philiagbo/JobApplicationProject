import { useEffect, useMemo, useRef, useState } from 'react'
import type { Job, SetupState } from './api.ts'
import { acceptNew, applyPoll, badgeText, emptyFeed, hide, put, tabTitle, total } from './lib/jobsFeed.ts'
import { allDone, badgeCount, needsSetup } from './lib/setup.ts'
import Jobs from './pages/Jobs.tsx'
import Profile from './pages/Profile.tsx'
import Queue from './pages/Queue.tsx'
import Settings from './pages/Settings.tsx'
import Setup from './pages/Setup.tsx'
import { navigate, onLinkClick, useRoute } from './router.ts'
import { usePoll } from './usePoll.ts'

const PAGES: Record<string, string> = {
  '/setup': 'Setup',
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
  const setup = usePoll<SetupState>('/api/setup', path === '/setup' ? 5000 : 30000)
  const { refresh: refreshSetup } = setup
  const page = PAGES[path]
  const title = page ?? 'Page not found'

  const lastPath = useRef(path)
  useEffect(() => {
    if (lastPath.current === path) return // first load and StrictMode's second mount keep focus where it is
    lastPath.current = path
    refreshSetup() // steps are finished on other pages; the badge and list follow
    if (!location.hash) document.querySelector<HTMLElement>('main h1')?.focus() // a deep link's target takes focus instead
  }, [path, refreshSetup])

  // ponytail: decided once per page load, so a person who returns to / later in the same load sees Jobs; Skip for now is the permanent switch.
  const [decided, setDecided] = useState(false)
  useEffect(() => {
    if (decided || !(setup.data || setup.error)) return
    setDecided(true)
    if (path === '/' && setup.data && needsSetup(setup.data)) navigate('/setup', true)
  }, [decided, path, setup.data, setup.error])

  const onSaved = () => {
    jobs.refresh()
    refreshSetup()
  }

  useEffect(() => {
    document.title = tabTitle(title, feed.pending.length)
  }, [title, feed.pending.length])

  return (
    <>
      <a className="skip-link" href="#main">Skip to main content</a>
      <header>
        <a className="brand" href="/" onClick={onLinkClick}>Job Helper</a>
        <nav aria-label="Main">
          {/* every step is editable on Profile or Settings, so a finished Setup leaves the nav (still reachable at /setup) */}
          {Object.entries(PAGES).filter(([to]) => !(to === '/setup' && path !== '/setup' && setup.data && allDone(setup.data))).map(([to, name]) => {
            const n = to === '/' ? (feed.loaded ? total(feed) : 0) : to === '/setup' && setup.data ? badgeCount(setup.data) : 0
            const label = to === '/setup' ? `Setup, ${n} ${n === 1 ? 'step' : 'steps'} to finish` : `Jobs, ${n} new ${n === 1 ? 'job' : 'jobs'}`
            return (
              <a
                key={to}
                href={to}
                onClick={onLinkClick}
                aria-current={to === path ? 'page' : undefined}
                aria-label={n > 0 ? label : undefined}
              >
                {name}
                {n > 0 && <span className="nav-badge" aria-hidden="true">{badgeText(n)}</span>}
              </a>
            )
          })}
        </nav>
      </header>
      <main id="main">
        {path === '/' && !decided && <p role="status" aria-busy="true">Loading Job Helper…</p>}
        {path === '/' && decided && <Jobs {...jobs} />}
        {path === '/setup' && <Setup setup={setup} />}
        {path === '/profile' && <Profile onSaved={onSaved} />}
        {path === '/settings' && <Settings onSaved={onSaved} />}
        {path === '/queue' && <Queue />}
        {path === '/dashboard' && (
          <Placeholder name={title} body="This page is not built yet. It will arrive in a later update." />
        )}
        {!page && <Placeholder name="Page not found" body="That page does not exist." />}
      </main>
    </>
  )
}
