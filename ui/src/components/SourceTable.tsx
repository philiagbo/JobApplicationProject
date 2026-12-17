import { sourceRows } from '../lib/dashboard.ts'
import type { Stats } from '../lib/dashboard.ts'

export default function SourceTable({ stats }: { stats: Stats }) {
  const { rows, max } = sourceRows(stats)
  if (rows.length === 0) return null
  return (
    <section aria-labelledby="by-job-website">
      <h2 id="by-job-website">By job website</h2>
      <p className="hint">Jobs found and applications made this week.</p>
      <table className="source-table">
        <colgroup>
          <col />
          <col className="col-found" />
          <col className="col-applied" />
        </colgroup>
        <thead>
          <tr>
            <th scope="col">Job website</th>
            <th scope="col">Found</th>
            <th scope="col">Applied</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.source}>
              <th scope="row">{r.label}</th>
              <td>
                {r.found}
                <progress className="bar" max={max} value={r.found} aria-hidden="true" />
              </td>
              <td>{r.applied}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}
