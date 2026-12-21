import { useEffect, useState } from 'react'
import { request } from '../api.ts'
import type { GmailState, Settings } from '../api.ts'
import { messageFor } from '../lib/errors.ts'
import { onLinkClick, useHashTarget } from '../router.ts'
import BackToSetup from '../components/BackToSetup.tsx'
import Field from '../components/Field.tsx'
import AdzunaConnect from '../components/AdzunaConnect.tsx'
import GmailConnect from '../components/GmailConnect.tsx'
import GoogleSignin from '../components/GoogleSignin.tsx'
import SourceStatus from '../components/SourceStatus.tsx'
import TagInput from '../components/TagInput.tsx'
import { formFrom, isDirty, payloadFrom, wholeNumberError } from '../lib/settingsForm.ts'
import type { Form } from '../lib/settingsForm.ts'

export default function SettingsPage({ onSaved }: { onSaved: () => void }) {
  const [saved, setSaved] = useState<Form | null>(null)
  const [form, setForm] = useState<Form | null>(null)
  const [loadError, setLoadError] = useState(false)
  const [retry, setRetry] = useState(0)
  const [gmail, setGmail] = useState<GmailState | null>(null)
  const [gmailError, setGmailError] = useState(false)
  const [gmailRetry, setGmailRetry] = useState(0)
  const [adzuna, setAdzuna] = useState(false)
  const [saving, setSaving] = useState(false)
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null)

  useEffect(() => {
    const ctrl = new AbortController()
    request<Settings>('GET', '/api/settings', undefined, ctrl.signal)
      .then((s) => {
        setSaved(formFrom(s))
        setForm(formFrom(s))
        setLoadError(false)
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setLoadError(true)
      })
    return () => ctrl.abort()
  }, [retry])

  useEffect(() => {
    let live = true
    request<GmailState>('GET', '/api/gmail')
      .then((g) => {
        if (!live) return
        setGmail(g)
        setGmailError(false)
      })
      .catch(() => live && setGmailError(true))
    return () => {
      live = false
    }
  }, [gmailRetry])

  const edit = (patch: Partial<Form>) => {
    setForm((f) => (f ? { ...f, ...patch } : f))
    setResult(null)
  }

  const save = async () => {
    if (!form) return
    setSaving(true)
    setResult(null)
    try {
      const s = await request<Settings>('PUT', '/api/settings', payloadFrom(form))
      setSaved(formFrom(s))
      setForm(formFrom(s))
      setResult({ ok: true, text: 'Settings saved. New jobs have been re-scored.' })
      onSaved()
    } catch (e) {
      setResult({ ok: false, text: messageFor(e, 'Could not save settings. Is the app still running? Try again.') })
    } finally {
      setSaving(false)
    }
  }

  useHashTarget(!!form && !!saved)

  const salaryError = form ? wholeNumberError(form.min_salary, 0) : ''
  const apiError = form ? wholeNumberError(form.api_poll_minutes, 1) : ''
  const gmailPollError = form ? wholeNumberError(form.gmail_poll_minutes, 1) : ''

  return (
    <div className="page-narrow">
      <BackToSetup />
      <h1 tabIndex={-1}>Settings</h1>
      {!form && !loadError && <p role="status">Loading settings…</p>}
      {loadError && (
        <div className="panel">
          <p>Could not load settings. Is the app still running?</p>
          <button type="button" className="btn btn-secondary" onClick={() => setRetry((n) => n + 1)}>Try again</button>
        </div>
      )}
      {form && saved && (
        <form onSubmit={(e) => { e.preventDefault(); void save() }}>
          <section>
            <h2>What to look for</h2>
            <TagInput
              id="career-fields"
              label="Career fields"
              hint="Job titles or areas you want, like Data Analyst or Marketing. Press Enter to add each one."
              placeholder="e.g. Data Analyst"
              addLabel="Add career field"
              emptyHint="Add at least one career field to start finding jobs."
              tags={form.career_fields}
              onChange={(career_fields) => edit({ career_fields })}
            />
            <TagInput
              id="excluded-words"
              label="Words to avoid"
              hint={'Jobs that mention these words are ranked lower, like "senior" or "night shift".'}
              placeholder="e.g. night shift"
              addLabel="Add word"
              tags={form.excluded_words}
              onChange={(excluded_words) => edit({ excluded_words })}
            />
            <Field
              id="min-salary"
              label="Minimum salary (£ per year)"
              hint="Jobs paying less are ranked lower. Use 0 for no minimum."
              error={salaryError}
              inputMode="numeric"
              value={form.min_salary}
              onChange={(min_salary) => edit({ min_salary })}
            />
          </section>
          <section>
            <h2>Job sites</h2>
            <Field
              id="location"
              label="Location"
              hint="Used when searching Reed and Adzuna, for example London. Leave empty to search everywhere. Jobs closer to it score higher. Distances come from postcodes.io."
              value={form.location}
              onChange={(location) => edit({ location })}
            />
            <Field
              id="reed-key"
              label="Reed API key"
              autoComplete="off"
              hint={
                <>
                  Reed is a UK job site. Without a key Job Helper skips it.{' '}
                  <a className="accent-link" href="https://www.reed.co.uk/developers" target="_blank" rel="noopener noreferrer">
                    Get a free key<span className="visually-hidden"> (opens in a new tab)</span>
                  </a>
                </>
              }
              value={form.reed_api_key}
              onChange={(reed_api_key) => edit({ reed_api_key })}
            />
          </section>
          <section>
            <h2>How often to check</h2>
            <Field
              id="api-poll"
              label="Check job sites every (minutes)"
              hint="Reed and Remotive."
              error={apiError}
              inputMode="numeric"
              value={form.api_poll_minutes}
              onChange={(api_poll_minutes) => edit({ api_poll_minutes })}
            />
            <Field
              id="gmail-poll"
              label="Check Gmail every (minutes)"
              hint="Only used when Gmail is connected."
              error={gmailPollError}
              inputMode="numeric"
              value={form.gmail_poll_minutes}
              onChange={(gmail_poll_minutes) => edit({ gmail_poll_minutes })}
            />
          </section>
          <button type="submit" className="btn btn-accent" disabled={saving || !isDirty(form, saved) || !!(salaryError || apiError || gmailPollError)}>Save settings</button>
          {result && <p role={result.ok ? 'status' : 'alert'} className={result.ok ? 'msg-ok' : 'msg-bad'}>{result.text}</p>}
        </form>
      )}
      {form && saved && (
        <>
          <section>
            <h2 id="adzuna" tabIndex={-1}>Adzuna</h2>
            <p className="hint">
              Adzuna searches many job sites at once. Need an ID and key?{' '}
              <a className="accent-link" href="/setup" onClick={onLinkClick}>The steps are in Setup</a>.
            </p>
            <AdzunaConnect onChange={setAdzuna} />
          </section>
          <GmailConnect gmail={gmail} loadError={gmailError} onRetry={() => setGmailRetry((n) => n + 1)} onChange={setGmail} />
          <GoogleSignin />
          <SourceStatus dirty={isDirty(form, saved)} hasReedKey={saved.reed_api_key !== ''} gmailConnected={gmail?.connected ?? false} adzunaConnected={adzuna} onChecked={onSaved} />
        </>
      )}
    </div>
  )
}
