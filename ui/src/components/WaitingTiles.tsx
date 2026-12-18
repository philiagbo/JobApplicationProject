import { oldestText } from '../lib/dashboard.ts'
import type { Waiting } from '../lib/dashboard.ts'
import { onLinkClick } from '../router.ts'

export default function WaitingTiles({ waiting: w }: { waiting: Waiting }) {
  if (w.strong === 0 && w.queue === 0) return null
  return (
    <section aria-labelledby="waiting">
      <h2 id="waiting">Waiting for you</h2>
      <ul className="tiles tiles-pair">
        <li className="tile">
          <p className="tile-label">Strong matches</p>
          <p className="tile-num">{w.strong}</p>
          <p className="hint">New jobs scoring {w.strong_score} or more</p>
          {w.strong > 0 && <p className="note-links"><a className="accent-link" href="/" onClick={onLinkClick}>Look at jobs</a></p>}
        </li>
        <li className="tile">
          <p className="tile-label">In your Apply queue</p>
          <p className="tile-num">{w.queue}</p>
          <p className="hint">{oldestText(w.queue_days)}</p>
          {w.queue > 0 && <p className="note-links"><a className="accent-link" href="/queue" onClick={onLinkClick}>Go to Apply queue</a></p>}
        </li>
      </ul>
    </section>
  )
}
