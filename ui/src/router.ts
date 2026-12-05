import { useSyncExternalStore } from 'react'
import type { MouseEvent } from 'react'

const subscribe = (cb: () => void) => {
  window.addEventListener('popstate', cb)
  window.addEventListener('navigate', cb) // dispatched by navigate()
  return () => {
    window.removeEventListener('popstate', cb)
    window.removeEventListener('navigate', cb)
  }
}

export const navigate = (to: string, replace = false) => {
  if (to === location.pathname) return
  if (replace) history.replaceState(null, '', to)
  else history.pushState(null, '', to)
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
  navigate(url.pathname)
}
