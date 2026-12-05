import type { SetupState } from '../api.ts'
import { introText, progressLine, rowView } from '../lib/setup.ts'

type Props = { setup: { data?: SetupState; error: Error | null; refresh: () => void } }

export default function Setup({ setup }: Props) {
  const { data } = setup
  return (
    <div className="panel">
      <h1 tabIndex={-1}>Setup</h1>
      {!data && !setup.error && <p role="status" aria-busy="true">Loading your setup steps…</p>}
      {data && <p className="setup-intro">{introText(data)}</p>}
      {data && <p role="status">{progressLine(data)}</p>}
      {data && (
        <ol className="steps">
          {data.steps.map((st, i) => {
            const v = rowView(st, data)
            return (
              <li key={st.id}>
                <span aria-hidden="true">{v.glyph}</span>
                <span className="visually-hidden">{v.prefix}</span>
                <span aria-hidden="true">{i + 1}. </span>
                <strong>{v.title}</strong>
                <span className="step-status">{v.status}</span>
              </li>
            )
          })}
        </ol>
      )}
    </div>
  )
}
