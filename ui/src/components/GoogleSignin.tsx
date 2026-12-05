import { useState } from 'react'
import { request } from '../api.ts'
import { messageFor } from '../lib/errors.ts'
import { usePoll } from '../usePoll.ts'

export default function GoogleSignin() {
  const status = usePoll<{ open: boolean }>('/api/browser/google-signin', 5000)
  const open = status.data?.open ?? false
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  const start = async () => {
    setPending(true)
    setError('')
    try {
      await request('POST', '/api/browser/google-signin')
    } catch (e) {
      setError(messageFor(e, 'Could not open the sign-in window. Is the app still running? Try again.'))
    } finally {
      setPending(false)
      status.refresh()
    }
  }

  return (
    <section>
      <h2 id="google-signin" tabIndex={-1}>Google sign-in</h2>
      <p id="google-signin-hint" className="hint">
        Opens the job browser so you can sign in to Google once. The autofill window closes first. Close the sign-in window when done; autofill pauses until then.
      </p>
      <button type="button" className="btn btn-secondary" aria-describedby="google-signin-hint" disabled={pending || open} onClick={() => void start()}>
        {pending ? 'Opening…' : open ? 'Sign-in window open' : 'Sign in to Google'}
      </button>
      {error && <p role="alert" className="msg-bad">{error}</p>}
    </section>
  )
}
