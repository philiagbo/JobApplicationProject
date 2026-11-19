import { useCallback, useEffect, useRef, useState } from 'react'
import { request } from './api.ts'
import type { Job } from './api.ts'
import { messageFor } from './lib/errors.ts'
import { nextFocusId } from './lib/jobsFeed.ts'

export type Action = 'dismiss' | 'queue'
export type Toast = { key: number; job: Job; text: string; failed?: boolean; undoing?: boolean }

const DONE = (t: string): Record<Action, string> => ({ dismiss: `Dismissed "${t}".`, queue: `Added "${t}" to your Apply queue.` })
const FAIL: Record<Action, string> = {
  dismiss: 'Could not dismiss this job. Is the app still running? Try again.',
  queue: 'Could not add this job to the queue. Is the app still running? Try again.',
}

// Optimistic dismiss / add-to-queue with one Undo toast. Only the status endpoints are called: the app never opens or submits an application.
export function useJobActions({ shown, hide, put }: { shown: Job[]; hide: (id: number) => void; put: (job: Job) => void }) {
  const [leaving, setLeaving] = useState<Set<number>>(new Set())
  const [errors, setErrors] = useState<Record<number, string>>({})
  const [toast, setToast] = useState<Toast | null>(null)
  const focusId = useRef<number | null>(null)
  const key = useRef(0)
  const timers = useRef(new Map<number, ReturnType<typeof setTimeout>>())

  const leave = (id: number, on: boolean) =>
    setLeaving((s) => {
      const n = new Set(s)
      if (on) n.add(id)
      else n.delete(id)
      return n
    })
  const setError = (id: number, text: string | null) =>
    setErrors((e) => {
      const n = { ...e }
      if (text === null) delete n[id]
      else n[id] = text
      return n
    })
  const closeToast = useCallback(() => setToast(null), [])

  // ids: the cards on screen, in order. Focus moves before anything is hidden (UI-SPEC Jobs 8).
  const act = (job: Job, action: Action, ids: number[]) => {
    const next = nextFocusId(ids, job.id)
    ;(next === null ? document.querySelector<HTMLElement>('main h1') : document.getElementById('more-' + next))?.focus()
    setError(job.id, null)
    leave(job.id, true)
    const timer = setTimeout(() => {
      timers.current.delete(job.id)
      hide(job.id)
      leave(job.id, false)
    }, 200)
    timers.current.set(job.id, timer)
    request<Job>('POST', `/api/jobs/${job.id}/${action}`)
      .then(() => setToast({ key: ++key.current, job, text: DONE(job.title)[action] }))
      .catch((e) => {
        clearTimeout(timer)
        timers.current.delete(job.id)
        leave(job.id, false)
        put(job)
        setError(job.id, messageFor(e, FAIL[action]))
      })
  }

  const undo = () => {
    if (!toast || toast.undoing || toast.failed) return
    const { job, key: k } = toast
    setToast({ ...toast, undoing: true })
    request<Job>('POST', `/api/jobs/${job.id}/undo`)
      .then((back) => {
        // An Undo that lands inside the 200 ms window must cancel the pending hide, or it would remove the restored job again.
        clearTimeout(timers.current.get(back.id))
        timers.current.delete(back.id)
        leave(back.id, false)
        put(back)
        focusId.current = back.id
        setToast((t) => (t && t.key === k ? null : t))
      })
      .catch((e) =>
        setToast((t) => (t && t.key === k ? { key: ++key.current, job, text: messageFor(e, 'Could not undo. Is the app still running? Try again.'), failed: true } : t)),
      )
  }

  // After the restored card has rendered; a card that is filtered out or past the page limit leaves focus alone.
  useEffect(() => {
    if (focusId.current === null) return
    document.getElementById('more-' + focusId.current)?.focus()
    focusId.current = null
  }, [shown])

  return { leaving, errors, toast, act, undo, closeToast }
}
