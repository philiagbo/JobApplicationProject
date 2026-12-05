import { useEffect, useSyncExternalStore } from 'react'
import type { MouseEvent } from 'react'

const subscribe = (cb: () => void) => {
  window.addEventListener('popstate', cb)
  window.addEventListener('navigate', cb) // dispatched by navigate()
  return () => {
    window.removeEventListener('popstate', cb)
    window.removeEventListener('navigate', cb)
  }
}

// `from` marks a link that came from another page (Setup's Go to links); the state survives a refresh and is null for any other navigation.
export const navigate = (to: string, replace = false, from?: string) => {
  if (to === location.pathname + location.hash) return
  const state = from ? { from } : null
  if (replace) history.replaceState(state, '', to)
  else history.pushState(state, '', to)
  window.dispatchEvent(new Event('navigate'))
}

export const useRoute = () => useSyncExternalStore(subscribe, () => location.pathname)

// Only a plain left-click on a same-origin link is ours; ctrl/cmd/shift/middle-click keep "open in new tab".
export function onLinkClick(e: MouseEvent<HTMLAnchorElement>) {
  const a = e.currentTarget
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
  if (a.hasAttribute('target')) return
  const url = new URL(a.href, location.href)
  if (url.origin !== location.origin) return
  e.preventDefault()
  navigate(url.pathname + url.hash, false, a.dataset.from)
}

// Once a page's data has loaded, scroll to and focus the element the URL hash names; a hash that matches nothing does nothing.
export function useHashTarget(ready: boolean) {
  useEffect(() => {
    const el = ready && location.hash ? document.getElementById(location.hash.slice(1)) : null
    // A field scrolls by its section title so the title stays in view above it.
    ;(el?.closest('section')?.querySelector('h2') ?? el)?.scrollIntoView()
    el?.focus({ preventScroll: true })
  }, [ready])
}
