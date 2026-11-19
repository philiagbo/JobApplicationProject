import { animate, motion, useMotionValue, useReducedMotion, useTransform } from 'motion/react'
import { useEffect, useImperativeHandle, useRef, type Ref } from 'react'
import type { Job } from '../api.ts'
import { decideSwipe } from '../lib/swipe.ts'
import type { Action } from '../useJobActions.ts'
import JobCard from './JobCard.tsx'

export type CardHandle = { fling: (action: Action) => void }

type Props = {
  job: Job
  error?: string
  onUpdated: (job: Job) => void
  onDone: (job: Job, action: Action) => void
  ref: Ref<CardHandle>
}

// The draggable top card, and the only file that imports motion. It calls onDone after the fly-off and never talks to the API.
export default function SwipeCard({ job, error, onUpdated, onDone, ref }: Props) {
  const x = useMotionValue(0)
  const el = useRef<HTMLDivElement>(null)
  const busy = useRef(false)
  const anim = useRef<ReturnType<typeof animate> | null>(null)
  const gone = useRef(false)
  const dragged = useRef(false)
  // MotionConfig does not cover a standalone animate (RESEARCH A4), so reduced motion is gated here.
  const reduce = useReducedMotion()
  const rotate = useTransform(x, [-200, 0, 200], [-12, 0, 12])
  const yes = useTransform(x, [0, 40, 120], [0, 0, 1])
  const no = useTransform(x, [-120, -40, 0], [1, 0, 0])

  // A fly-off that ends after this card was removed (poll, Undo, page change) must call nothing.
  useEffect(() => {
    gone.current = false
    return () => {
      gone.current = true
      anim.current?.stop()
    }
  }, [])

  const fling = (action: Action) => {
    if (busy.current) return
    busy.current = true
    // A grab mid-flight would stop() the fly-off, whose promise then never resolves and busy stays latched. Make the card untouchable instead.
    if (el.current) el.current.style.pointerEvents = 'none'
    if (reduce) {
      onDone(job, action)
      return
    }
    const dir = action === 'queue' ? 1 : -1
    anim.current = animate(x, dir * (window.innerWidth + 100), { duration: 0.2 })
    anim.current.then(() => {
      if (!gone.current) onDone(job, action)
    })
  }
  useImperativeHandle(ref, () => ({ fling }))

  return (
    <motion.div
      ref={el}
      className="deck-card"
      drag="x"
      dragMomentum={false}
      style={{ x, rotate: reduce ? 0 : rotate }}
      onPointerDownCapture={() => {
        dragged.current = false
      }}
      onDragStart={() => {
        dragged.current = true
      }}
      // The card moves with the pointer, so a drag that began on a button or link ends with a click on it. detail 0 is a keyboard click: let it through.
      onClickCapture={(e) => {
        if (dragged.current && e.detail > 0) {
          e.preventDefault()
          e.stopPropagation()
        }
      }}
      onDragEnd={(_, info) => {
        const action = decideSwipe(info.offset.x, info.velocity.x, el.current?.offsetWidth ?? 320)
        if (action) fling(action)
        else anim.current = animate(x, 0, reduce ? { duration: 0 } : { type: 'spring', stiffness: 500, damping: 40 })
      }}
    >
      <motion.span className="deck-stamp deck-stamp-no" aria-hidden="true" style={{ opacity: no }}>✕ Dismiss</motion.span>
      <motion.span className="deck-stamp deck-stamp-yes" aria-hidden="true" style={{ opacity: yes }}>✓ Add to queue</motion.span>
      <JobCard job={job} actions={false} onAction={onDone} onUpdated={onUpdated} error={error} />
    </motion.div>
  )
}
