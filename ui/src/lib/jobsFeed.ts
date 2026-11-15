import type { Job } from '../api.ts'

// ponytail: `removed` is never pruned within a session (the set stays tiny); it resets on reload.
export type Feed = { shown: Job[]; pending: Job[]; seen: Set<number>; removed: Set<number>; loaded: boolean }

export const emptyFeed: Feed = { shown: [], pending: [], seen: new Set(), removed: new Set(), loaded: false }

// Same order as the server: ORDER BY score DESC, id DESC.
export const byScore = (a: Job, b: Job) => b.score - a.score || b.id - a.id

export const mergeByScore = (list: Job[], incoming: Job[]) =>
  [...list.filter((j) => !incoming.some((i) => i.id === j.id)), ...incoming].sort(byScore)

export function applyPoll(feed: Feed, polled: Job[]): Feed {
  const jobs = polled.filter((j) => !feed.removed.has(j.id)) // a poll already in flight must not resurrect a hidden job
  if (!feed.loaded) {
    return { ...feed, shown: [...jobs].sort(byScore), pending: [], seen: new Set([...feed.seen, ...jobs.map((j) => j.id)]), loaded: true }
  }
  return {
    ...feed,
    shown: jobs.filter((j) => feed.seen.has(j.id)).sort(byScore),
    pending: jobs.filter((j) => !feed.seen.has(j.id)).sort(byScore),
  }
}

export const acceptNew = (feed: Feed): Feed => ({
  ...feed,
  shown: mergeByScore(feed.shown, feed.pending),
  pending: [],
  seen: new Set([...feed.seen, ...feed.pending.map((j) => j.id)]),
})

export const hide = (feed: Feed, id: number): Feed => ({
  ...feed,
  shown: feed.shown.filter((j) => j.id !== id),
  pending: feed.pending.filter((j) => j.id !== id),
  removed: new Set([...feed.removed, id]),
})

// Undo success, a failed action returning, a pasted re-score: back in place, never "new".
export const put = (feed: Feed, job: Job): Feed => ({
  ...feed,
  shown: mergeByScore(feed.shown, [job]),
  pending: feed.pending.filter((j) => j.id !== job.id),
  seen: new Set([...feed.seen, job.id]),
  removed: new Set([...feed.removed].filter((id) => id !== job.id)),
})

export const total = (feed: Feed) => feed.shown.length + feed.pending.length

export function nextFocusId(ids: number[], id: number): number | null {
  const i = ids.indexOf(id)
  if (i < 0) return null
  return ids[i + 1] ?? ids[i - 1] ?? null
}

export const badgeText = (n: number) => (n <= 0 ? '' : n > 99 ? '99+' : String(n))

export const tabTitle = (page: string, unread: number) => `${unread > 0 ? `(${unread}) ` : ''}${page} · Job Helper`
