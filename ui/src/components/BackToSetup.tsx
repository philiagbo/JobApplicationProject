import { onLinkClick } from '../router.ts'

// Shown only when a Setup "Go to" link brought the person here (history.state survives a refresh).
export default function BackToSetup() {
  const fromSetup = (history.state as { from?: string } | null)?.from === '/setup'
  return fromSetup ? (
    <a className="accent-link back-link" href="/setup" onClick={onLinkClick}>
      <span aria-hidden="true">← </span>Back to Setup
    </a>
  ) : null
}
