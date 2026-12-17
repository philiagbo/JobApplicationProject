import { COUNTS, LABELS, avgDelta, avgText, deltaLine } from '../lib/dashboard.ts'
import type { Delta, Stats } from '../lib/dashboard.ts'

// The glyph is hidden from screen readers and the word is read instead: "Up 3 from 12 last week".
function DeltaLine({ d }: { d: Delta }) {
  return (
    <p className="hint">
      {d.glyph && <span aria-hidden="true">{d.glyph} </span>}
      {d.word && <span className="visually-hidden">{d.word} </span>}
      {d.text}
    </p>
  )
}

export default function StatTiles({ stats }: { stats: Stats }) {
  const { this_week: now, last_week: before } = stats
  return (
    <section aria-labelledby="this-week">
      <h2 id="this-week">This week</h2>
      <p className="hint">The last 7 days, compared with the 7 days before.</p>
      <ul className="tiles">
        {COUNTS.map((k) => (
          <li className="tile" key={k}>
            <p className="tile-label">{LABELS[k]}</p>
            <p className="tile-num">{now[k].total}</p>
            <DeltaLine d={deltaLine(now[k].total, before[k].total)} />
          </li>
        ))}
        <li className="tile">
          <p className="tile-label">Average match score</p>
          <p className="tile-num">
            {now.avg_score === null ? (
              <>
                <span aria-hidden="true">—</span>
                <span className="visually-hidden">No applied jobs</span>
              </>
            ) : (
              avgText(now.avg_score)
            )}
          </p>
          <DeltaLine d={avgDelta(now.avg_score, before.avg_score)} />
        </li>
      </ul>
    </section>
  )
}
