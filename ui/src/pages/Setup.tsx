import { useState } from 'react'
import type { SetupState } from '../api.ts'
import SetupStep from '../components/SetupStep.tsx'
import { firstOpenId, introText, progressLine } from '../lib/setup.ts'

type Props = { setup: { data?: SetupState; error: Error | null; refresh: () => void } }

export default function Setup({ setup }: Props) {
  const { data } = setup
  // The open row is decided once, from the first response, so a poll never opens or closes a row the person touched.
  const [firstOpen, setFirstOpen] = useState(data ? firstOpenId(data) : undefined)
  if (firstOpen === undefined && data) setFirstOpen(firstOpenId(data))
  return (
    <div className="panel">
      <h1 tabIndex={-1}>Setup</h1>
      {!data && !setup.error && <p role="status" aria-busy="true">Loading your setup steps…</p>}
      {data && <p className="setup-intro">{introText(data)}</p>}
      {data && <p role="status">{progressLine(data)}</p>}
      {data && (
        <ol className="steps">
          {data.steps.map((st, i) => (
            <SetupStep key={st.id} step={st} setup={data} n={i + 1} open={st.id === firstOpen} />
          ))}
        </ol>
      )}
    </div>
  )
}
