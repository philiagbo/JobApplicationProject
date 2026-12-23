import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Job } from '../api.ts'
import { actionForKey, pickTop } from '../lib/swipe.ts'
import type { Action } from '../useJobActions.ts'
import SwipeCard, { type CardHandle } from './SwipeCard.tsx'

type Props = {
  jobs: Job[]
  leaving: Set<number>
  errors: Record<number, string>
  onAction: (job: Job, action: Action) => void
  onUpdated: (job: Job) => void
}

// One card at a time. The deck only calls onAction (useJobActions.act): it never talks to the API or navigates.
export default function SwipeDeck({ jobs, leaving, errors, onAction, onUpdated }: Props) {
  // A pasted description re-scores the card; the pin keeps it (and its saved message) on top until the next action.
  const [pinned, setPinned] = useState<number | null>(null)
  const [acted, setActed] = useState(false) // the how-to hint goes once the person has moved a card
  const top = pickTop(jobs, leaving, pinned)
  const deck = useRef<HTMLDivElement>(null)
  const prevTop = useRef<number | null>(null)
  const card = useRef<CardHandle>(null)

  const done = (job: Job, action: Action) => {
    setPinned(null)
    setActed(true)
    onAction(job, action)
  }
  // The buttons and keys fly the card off the same way a drag does; the card calls done when it lands.
  const go = (action: Action) => card.current?.fling(action)

  // Re-subscribes after every render, so the handler always sees the current top card and go; the cleanup keeps StrictMode from leaving two.
  // A layout effect, so no key press falls between a card appearing and its listener.
  useLayoutEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof Element && !!e.target.closest('input, textarea, select, [contenteditable]')
      const action = actionForKey({ key: e.key, altKey: e.altKey, ctrlKey: e.ctrlKey, metaKey: e.metaKey, shiftKey: e.shiftKey, repeat: e.repeat, defaultPrevented: e.defaultPrevented, typing })
      if (!action || !top) return
      e.preventDefault()
      go(action)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  })

  // 04.2 Jobs rule 8 for the deck: when the top card changes, focus the new card's More details if focus was lost or inside the deck.
  // Page load and view switches (no previous top), typing in filters, the pill and Undo (useJobActions focuses) stay untouched.
  const topId = top?.id ?? null
  useEffect(() => {
    const active = document.activeElement
    if (prevTop.current !== null && topId !== null && topId !== prevTop.current && (!active || active === document.body || deck.current?.contains(active))) {
      document.getElementById('more-' + topId)?.focus()
    }
    prevTop.current = topId
  }, [topId])

  if (!top) return null
  const who = `${top.title}${top.company ? ` at ${top.company}` : ''}`

  return (
    <div className="deck" ref={deck}>
      <div className="deck-stage">
        <SwipeCard
          key={top.id}
          ref={card}
          job={top}
          error={errors[top.id]}
          onDone={done}
          onUpdated={(job) => {
            setPinned(job.id)
            onUpdated(job)
          }}
        />
      </div>
      <div className="deck-actions">
        <button type="button" className="btn btn-secondary" aria-label={`Dismiss job: ${who}`} aria-keyshortcuts="ArrowLeft" onClick={() => go('dismiss')}>
          <span aria-hidden="true">✕ </span>Dismiss job
        </button>
        <button type="button" className="btn btn-strong" aria-label={`Apply: ${who}`} aria-keyshortcuts="ArrowRight" onClick={() => go('queue')}>
          <span aria-hidden="true">✓ </span>Apply
        </button>
      </div>
      {!acted && <p className="hint deck-hint">Drag the card left to dismiss it or right to add it to your queue. You can also use the buttons or the left and right arrow keys.</p>}
    </div>
  )
}
