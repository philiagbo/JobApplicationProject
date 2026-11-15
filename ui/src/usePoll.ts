import { useCallback, useEffect, useRef, useState } from 'react'
import { request } from './api.ts'

// GET `url` now and every `intervalMs` while the tab is visible; refetch as soon as it becomes visible again.
// A failed poll keeps the last `data` and sets `error`.
export function usePoll<T>(url: string, intervalMs = 30000) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState<Error | null>(null)
  const [loading, setLoading] = useState(true)
  const loadRef = useRef<() => void>(() => {})

  useEffect(() => {
    let ctrl: AbortController | undefined
    const load = () => {
      ctrl?.abort()
      const mine = (ctrl = new AbortController())
      request<T>('GET', url, undefined, mine.signal).then(
        (d) => {
          if (mine.signal.aborted) return
          setData(d)
          setError(null)
          setLoading(false)
        },
        (e) => {
          if (mine.signal.aborted) return
          setError(e instanceof Error ? e : new Error(String(e)))
          setLoading(false)
        },
      )
    }
    loadRef.current = load
    const onVisible = () => {
      if (!document.hidden) load()
    }
    load()
    const timer: ReturnType<typeof setInterval> = setInterval(onVisible, intervalMs)
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisible)
      ctrl?.abort()
    }
  }, [url, intervalMs])

  const refresh = useCallback(() => loadRef.current(), [])
  return { data, error, loading, refresh }
}
