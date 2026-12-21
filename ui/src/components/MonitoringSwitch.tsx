import { useState } from 'react'
import { request } from '../api.ts'
import { messageFor } from '../lib/errors.ts'
import { usePoll } from '../usePoll.ts'

// Off restarts Job Helper's window as a normal browser: one a program controls tells every site so, and some job sites block it.
export default function MonitoringSwitch() {
  const status = usePoll<{ on: boolean; signin: boolean }>('/api/browser/monitoring', 5000)
  const on = status.data?.on ?? true
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  const toggle = async () => {
    setPending(true)
    setError('')
    try {
      await request(on ? 'DELETE' : 'POST', '/api/browser/monitoring')
    } catch (e) {
      setError(messageFor(e, `Could not turn page monitoring ${on ? 'off' : 'on'}. Is the app still running? Try again.`))
    } finally {
      setPending(false)
      status.refresh()
    }
  }

  return (
    <section>
      <h2>Page monitoring: {on ? 'on' : 'off'}</h2>
      <p id="monitoring-hint" className="hint">
        {on
          ? "Job Helper fills in applications in its own window. Some job sites, such as CV-Library, block a browser a program controls. If a site blocks you, turn this off: the window closes and opens again as a normal browser. Open application tabs close, so finish them first."
          : 'Job Helper\'s window is a normal browser now, so sites that block automated browsers let you in. Nothing is filled in until you turn monitoring back on, which closes that window and opens Job Helper again. Click Mark as applied on jobs you finish meanwhile.'}
      </p>
      <button type="button" className={on ? 'btn btn-secondary' : 'btn btn-strong'} aria-describedby="monitoring-hint" disabled={pending || (on && status.data?.signin)} onClick={() => void toggle()}>
        {pending ? (on ? 'Turning off…' : 'Turning on…') : on ? 'Turn off page monitoring' : 'Turn monitoring back on'}
      </button>
      {on && status.data?.signin && <p className="hint">Finish signing in to Google in Settings first.</p>}
      {error && <p role="alert" className="msg-bad">{error}</p>}
    </section>
  )
}
