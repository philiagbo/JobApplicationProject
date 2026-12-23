import { useEffect, useState } from 'react'
import { request } from '../api.ts'
import type { Profile } from '../api.ts'
import BackToSetup from '../components/BackToSetup.tsx'
import CoverLetter from '../components/CoverLetter.tsx'
import Field from '../components/Field.tsx'
import SavedAnswers from '../components/SavedAnswers.tsx'
import TagInput from '../components/TagInput.tsx'
import { messageFor } from '../lib/errors.ts'
import { detailsFrom } from '../lib/profileForm.ts'
import type { Details } from '../lib/profileForm.ts'
import { isDirty } from '../lib/settingsForm.ts'
import { useHashTarget } from '../router.ts'

export default function ProfilePage({ onSaved }: { onSaved: () => void }) {
  const [saved, setSaved] = useState<Details | null>(null)
  const [form, setForm] = useState<Details | null>(null)
  const [cvFile, setCvFile] = useState('')
  const [letter, setLetter] = useState<{ saved: string; standard: string } | null>(null)
  const [loadError, setLoadError] = useState(false)
  const [retry, setRetry] = useState(0)
  const [uploading, setUploading] = useState(false)
  const [uploadResult, setUploadResult] = useState<{ ok: boolean; text: string } | null>(null)
  const [saving, setSaving] = useState(false)
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null)

  useEffect(() => {
    const ctrl = new AbortController()
    request<Profile>('GET', '/api/profile', undefined, ctrl.signal)
      .then((p) => {
        setSaved(detailsFrom(p))
        setForm(detailsFrom(p))
        setCvFile(p.cv_file)
        setLetter({ saved: p.cover_letter, standard: p.cover_letter_default })
        setLoadError(false)
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setLoadError(true)
      })
    return () => ctrl.abort()
  }, [retry])

  const upload = async (file: File) => {
    setUploadResult(null)
    // Mirrors app.py MAX_CV_BYTES: the server answers after reading 10 MB, and the browser can see a reset instead of the 400.
    if (file.size > 10 * 1024 * 1024) {
      setUploadResult({ ok: false, text: 'CV is larger than 10 MB' })
      return
    }
    setUploading(true)
    try {
      const fd = new FormData()
      fd.append('cv', file)
      const p = await request<Profile>('POST', '/api/profile/cv', fd)
      setSaved(detailsFrom(p))
      setForm(detailsFrom(p))
      setCvFile(p.cv_file)
      setResult(null)
      setUploadResult({ ok: true, text: 'CV uploaded. Check your details below.' })
      onSaved()
    } catch (e) {
      setUploadResult({ ok: false, text: messageFor(e, 'Could not upload your CV. Is the app still running? Try again.') })
    } finally {
      setUploading(false)
    }
  }

  const edit = (patch: Partial<Details>) => {
    setForm((f) => (f ? { ...f, ...patch } : f))
    setResult(null)
  }

  const save = async () => {
    if (!form) return
    setSaving(true)
    setResult(null)
    try {
      const p = await request<Profile>('PUT', '/api/profile', form)
      setSaved(detailsFrom(p))
      setForm(detailsFrom(p))
      setCvFile(p.cv_file)
      setResult({ ok: true, text: 'Profile saved. New jobs have been re-scored.' })
      onSaved()
    } catch (e) {
      setResult({ ok: false, text: messageFor(e, 'Could not save your profile. Is the app still running? Try again.') })
    } finally {
      setSaving(false)
    }
  }

  const dirty = !!form && !!saved && isDirty(form, saved)
  useHashTarget(!!form && !!saved)

  return (
    <div className="page-narrow">
      <BackToSetup />
      <h1 tabIndex={-1}>Profile</h1>
      <p>Autofill uses these to fill application forms. Upload your CV to fill them in, then check and correct them.</p>
      {!form && !loadError && <p role="status">Loading your profile…</p>}
      {loadError && (
        <div className="panel">
          <p>Could not load your profile. Is the app still running?</p>
          <button type="button" className="btn btn-secondary" onClick={() => setRetry((n) => n + 1)}>Try again</button>
        </div>
      )}
      {form && saved && (
        <form noValidate onSubmit={(e) => { e.preventDefault(); void save() }}>
          <section>
            <h2 id="your-cv" tabIndex={-1}>Your CV</h2>
            <p>{cvFile ? `Saved CV: ${cvFile}` : 'No CV uploaded'}</p>
            <div className="field">
              <label htmlFor="cv-file">Upload your CV</label>
              <p id="cv-file-hint" className="hint">PDF or Word (.docx), up to 10 MB. It fills in empty details and adds new skills; anything you have typed is kept.</p>
              <input
                id="cv-file"
                type="file"
                accept=".pdf,.docx"
                aria-describedby={dirty ? 'cv-file-hint cv-file-dirty' : 'cv-file-hint'}
                disabled={uploading || dirty}
                onChange={(e) => {
                  const file = e.target.files?.[0]
                  e.target.value = ''
                  if (file) void upload(file)
                }}
              />
              {dirty && <p id="cv-file-dirty" className="hint">Save your details first, then upload.</p>}
            </div>
            {uploading && <p role="status">Reading your CV…</p>}
            {uploadResult && <p role={uploadResult.ok ? 'status' : 'alert'} className={uploadResult.ok ? 'msg-ok' : 'msg-bad'}>{uploadResult.text}</p>}
            <TagInput
              id="profile-skills"
              label="Skills"
              hint="Used to rank jobs and in your cover letter. Press Enter to add each one, then use Save details below."
              placeholder="e.g. Excel"
              addLabel="Add skill"
              tags={form.skills}
              onChange={(skills) => edit({ skills })}
            />
          </section>
          <section>
            <h2 id="your-details" tabIndex={-1}>Your details</h2>
            <Field
              id="profile-name"
              label="Full name"
              autoComplete="name"
              hint="Autofill splits this at the first space: the first word is your first name, the rest is your last name."
              value={form.name}
              onChange={(name) => edit({ name })}
            />
            <Field id="profile-email" label="Email" type="email" autoComplete="email" value={form.email} onChange={(email) => edit({ email })} />
            <Field id="profile-phone" label="Phone (optional)" type="tel" autoComplete="tel" value={form.phone} onChange={(phone) => edit({ phone })} />
            <Field
              id="profile-linkedin"
              label="LinkedIn URL"
              type="url"
              autoComplete="url"
              hint="Your LinkedIn profile address, for forms that ask for it."
              value={form.linkedin}
              onChange={(linkedin) => edit({ linkedin })}
            />
            <button type="submit" className="btn btn-accent" disabled={saving || uploading || !dirty} aria-describedby={dirty ? undefined : 'save-details-hint'}>
              Save details
            </button>
            {!dirty && !result && <p id="save-details-hint" className="hint">Nothing to save yet. Change your details or skills first.</p>}
            {result && <p role={result.ok ? 'status' : 'alert'} className={result.ok ? 'msg-ok' : 'msg-bad'}>{result.text}</p>}
          </section>
        </form>
      )}
      {form && saved && letter && <CoverLetter saved={letter.saved} standard={letter.standard} onSaved={onSaved} />}
      {form && saved && <SavedAnswers onSaved={onSaved} />}
    </div>
  )
}
