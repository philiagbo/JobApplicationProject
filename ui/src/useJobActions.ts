import { useCallback, useEffect, useRef, useState } from 'react'
import { request } from './api.ts'
import type { Job } from './api.ts'
import { messageFor } from './lib/errors.ts'
import { nextFocusId } from './lib/jobsFeed.ts'

export type Action = 'dismiss' | 'queue'
export type QueueAction = 'skip' | 'applied'
export type Toast<T = Job> = { key: number; job?: T; text: string; failed?: boolean; undoing?: boolean }

// applied has no toast and no Undo (06 D-11, D-16)
const DONE = (t: string): Record<Action | QueueAction, string | null> => ({
  dismiss: `Dismissed "${t}".`,
  queue: `Added "${t}" to your Apply queue.`,
  skip: `Skipped "${t}".`,
  applied: null,
})
const FAIL: Record<Action | QueueAction, string> = {
  dismiss: 'Could not dismiss this job. Is the app still running? Try again.',
  queue: 'Could not add this job to the queue. Is the app still running? Try again.',
  skip: 'Could not skip this job. Is the app still running? Try again.',
  applied: 'Could not mark this job as applied. Is the app still running? Try again.',
}

// Optimistic dismiss / add-to-queue / skip / mark-applied with one Undo toast. Only the status endpoints are called: the app never submits an application.
// T is the row type (a feed Job, or a queue row); fromApi turns the job dict /undo returns into a T, focusPrefix names the focus target ids.
export function useJobActions<T extends { id: number; title: string } = Job>({ shown, hide, put, focusPrefix = 'more-', fromApi }: {
  shown: T[]
  hide: (id: number) => void
  put: (job: T) => void
  focusPrefix?: string
  fromApi?: (job: Job) => T
}) {
  const [leaving, setLeaving] = useState<Set<number>>(new Set())
  const [errors, setErrors] = useState<Record<number, string>>({})
  const [toast, setToast] = useState<Toast<T> | null>(null)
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
  // A plain message in the same slot: no job, no Undo (failed hides the Undo button).
  const notify = (text: string) => setToast({ key: ++key.current, text, failed: true })

  // ids: the cards on screen, in order. Focus moves before anything is hidden (UI-SPEC Jobs 8).
  const act = (job: T, action: Action | QueueAction, ids: number[]) => {
    const next = nextFocusId(ids, job.id)
    ;(next === null ? document.querySelector<HTMLElement>('main h1') : document.getElementById(focusPrefix + next))?.focus()
    setError(job.id, null)
    leave(job.id, true)
    const timer = setTimeout(() => {
      timers.current.delete(job.id)
      hide(job.id)
      leave(job.id, false)
    }, 200)
    timers.current.set(job.id, timer)
    request<Job>('POST', `/api/jobs/${job.id}/${action}`)
      .then(() => {
        const text = DONE(job.title)[action]
        if (text !== null) setToast({ key: ++key.current, job, text })
      })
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
    if (!job) return
    setToast({ ...toast, undoing: true })
    request<Job>('POST', `/api/jobs/${job.id}/undo`)
      .then((dict) => {
        const back = fromApi ? fromApi(dict) : (dict as unknown as T)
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
    document.getElementById(focusPrefix + focusId.current)?.focus()
    focusId.current = null
  }, [shown, focusPrefix])

  return { leaving, errors, toast, act, undo, closeToast, notify }
}
