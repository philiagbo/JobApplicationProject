export class NetworkError extends Error {}

// API errors are shown as-is; anything without a usable message gets a status line.
export function errorText(status: number, body: unknown): string {
  const e = (body as { error?: unknown } | null)?.error
  return typeof e === 'string' && e ? e : `Request failed (${status})`
}

// A rejected fetch becomes the caller's own "Is the app still running?" sentence.
export function messageFor(err: unknown, fallback: string): string {
  if (err instanceof NetworkError) return fallback
  return err instanceof Error && err.message ? err.message : fallback
}
