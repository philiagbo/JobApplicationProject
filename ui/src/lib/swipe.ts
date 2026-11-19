import type { Action } from '../useJobActions.ts'

// The card on top: the pinned job if it is still here and not mid-action, else the first job not mid-action.
// No sorting: the feed already orders by score desc, id desc.
export function pickTop<T extends { id: number }>(jobs: T[], leaving: Set<number>, pinnedId: number | null): T | null {
  const live = jobs.filter((j) => !leaving.has(j.id))
  return live.find((j) => j.id === pinnedId) ?? live[0] ?? null
}

export type KeyInfo = {
  key: string
  altKey: boolean
  ctrlKey: boolean
  metaKey: boolean
  shiftKey: boolean
  repeat: boolean
  defaultPrevented: boolean
  typing: boolean
}

// ArrowLeft dismisses, ArrowRight queues. Never with a modifier (Alt+Left is Back on Windows), on repeat, while typing, or when something else handled the key.
export function actionForKey(e: KeyInfo): Action | null {
  if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.repeat || e.typing || e.defaultPrevented) return null
  return e.key === 'ArrowLeft' ? 'dismiss' : e.key === 'ArrowRight' ? 'queue' : null
}

// ponytail: fixed thresholds, tuned at the human check; no settings UI.
export const FAR_PX = 120
export const FAR_FRACTION = 0.4
export const FLICK_VELOCITY = 500
export const FLICK_MIN_PX = 40

// Release decision from motion's offset (px) and velocity (px/s). Right queues, left dismisses; null springs back.
export function decideSwipe(offsetX: number, velocityX: number, width: number): Action | null {
  const dir = Math.sign(offsetX)
  if (dir === 0) return null
  const far = Math.abs(offsetX) >= Math.min(FAR_PX, width * FAR_FRACTION)
  const flick = Math.abs(velocityX) >= FLICK_VELOCITY && Math.sign(velocityX) === dir && Math.abs(offsetX) >= FLICK_MIN_PX
  return far || flick ? (dir > 0 ? 'queue' : 'dismiss') : null
}
