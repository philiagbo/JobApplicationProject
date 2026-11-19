export type View = 'swipe' | 'list'
export const VIEW_KEY = 'jobhelper.view'
export const DEFAULT_VIEW: View = 'swipe'

// The stored string is untrusted: only these two exact values are kept.
export function parseView(raw: string | null): View {
  return raw === 'swipe' || raw === 'list' ? raw : DEFAULT_VIEW
}

// The store is a getter because touching localStorage itself throws when storage is blocked.
export function readView(store: () => Pick<Storage, 'getItem'>): View {
  try {
    return parseView(store().getItem(VIEW_KEY))
  } catch {
    return DEFAULT_VIEW
  }
}

// ponytail: no storage event listener; cross-tab sync is out of scope.
export function saveView(store: () => Pick<Storage, 'setItem'>, v: View): void {
  try {
    store().setItem(VIEW_KEY, v)
  } catch {
    // blocked storage: the choice is simply not remembered
  }
}
