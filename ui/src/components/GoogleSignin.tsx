import { useState } from 'react'
import { request } from '../api.ts'
import { messageFor } from '../lib/errors.ts'
import { usePoll } from '../usePoll.ts'

export default function GoogleSignin() {
  const status = usePoll<{ open: boolean }>('/api/browser/google-signin', 5000)
  const open = status.data?.open ?? false
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [finished, setFinished] = useState(false)

  // Finishing needs a button: on a Mac the browser keeps running after its window is closed, so the app cannot tell.
  const toggle = async () => {
    setPending(true)
    setError('')
    setFinished(false)
    try {
      await request(open ? 'DELETE' : 'POST', '/api/browser/google-signin')
      setFinished(open)
    } catch (e) {
      setError(messageFor(e, `Could not ${open ? 'close' : 'open'} the sign-in window. Is the app still running? Try again.`))
    } finally {
      setPending(false)
      status.refresh()
    }
  }

  return (
    <section>
      <h2 id="google-signin" tabIndex={-1}>Google sign-in</h2>
      <p id="google-signin-hint" className="hint">
        Opens a separate browser window just for Job Helper, so you can sign in to Google once. Your normal browser stays open. The autofill window closes first, and autofill pauses until you click I've finished signing in.
      </p>
      <button type="button" className={open ? 'btn btn-strong' : 'btn btn-secondary'} aria-describedby="google-signin-hint" disabled={pending} onClick={() => void toggle()}>
        {pending ? (open ? 'Closing…' : 'Opening…') : open ? "I've finished signing in" : 'Sign in to Google'}
      </button>
      {finished && !open && <p role="status" className="msg-ok">Sign-in window closed. Autofill can carry on.</p>}
      {error && <p role="alert" className="msg-bad">{error}</p>}
    </section>
  )
}
