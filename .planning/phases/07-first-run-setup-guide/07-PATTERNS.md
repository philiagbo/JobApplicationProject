# Phase 7: First-run Setup Guide - Pattern Map

**Mapped:** 2026-12-05
**Files analyzed:** 20 new/modified
**Analogs found:** 17 / 20 (Start.bat, README.txt, package.py have none; RESEARCH sketches are the source)

All analogs below are git-tracked (verified with `git ls-files`).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `api/setup_state.py` (new) | service | request-response (read-only facts) | `api/watcher.py` `gmail_account` + `app.py` `watcher_status` | role-match |
| `api/app.py` (+`/api/setup`, `/api/setup/skip`, `__main__`) | route | request-response | `app.py` L129-146 (`/api/watcher`, `/api/gmail`); `__main__` L407-413 | exact |
| `api/sources.py` / `alerts.py` / `watcher.py` (SourceAuthError, `auth` flag) | service | batch | `alerts.GmailAuthError` (alerts.py:31), `watcher.py:102-108` STATUS | exact |
| `api/db.py` (no DEFAULTS change; raw rows) | model | CRUD | `db.get_raw/set_raw` (db.py:156-167) | exact |
| `api/test_setup.py` (new) | test | request-response | `api/test_gmail.py` (plain-script, temp DB, MemKeyring) | exact |
| `api/test_ui_smoke.py` (`fresh()` sets skip flag + new setup tests) | test | request-response | `test_ui_smoke.py:129-135` | exact |
| `ui/src/lib/setup.ts` + `setup.test.ts` (new) | utility | transform | `ui/src/lib/sources.ts` + `sources.test.ts` | exact |
| `ui/src/lib/setupSteps.ts` (new) | config | static data | `ui/src/lib/sources.ts` `NAMES` map (data-only module) | partial |
| `ui/src/pages/Setup.tsx`, `components/SetupStep.tsx` (new) | component | request-response (polled) | `components/GoogleSignin.tsx`, `components/SourceStatus.tsx` | role-match |
| `ui/src/components/BackToSetup.tsx`, `CoverLetter.tsx` (new) | component | CRUD | `GoogleSignin.tsx` (request/messageFor/pending/error) | role-match |
| `ui/src/router.ts` (hash keep, `state.from`, `useHashTarget`) | utility | event-driven | itself (`router.ts` L12-30) | exact |
| `ui/src/App.tsx` (PAGES, setup poll, badge, redirect, gate) | provider | polling | `App.tsx` `useJobs` + nav badge | exact |
| `ui/src/pages/Settings.tsx`, `Profile.tsx`, `GmailConnect.tsx`, `GoogleSignin.tsx`, `QuestionsBox.tsx` (ids, back link) | component | edit | themselves (`<h2>` at the listed lines) | exact |
| `ui/src/index.css` (`/* Setup */` block) | config | styling | `.nav-badge` rule (index.css:82-89) | role-match |
| `Start.bat`, `README.txt` (new) | config | batch | none | no analog |
| `package.py` (new) | utility | file-I/O | none (RESEARCH sketch) | no analog |
| `.gitattributes`, `.gitignore` (+`dist/`) | config | n/a | `.gitignore` | exact |
| `.planning/ROADMAP.md` criterion 1 reword | doc | n/a | n/a | n/a |

## Pattern Assignments

### `api/app.py` routes (route, request-response)

**Analog:** `api/app.py` L129-146. Imports already exist (L1-18); add `import setup_state`.

```python
@app.get("/api/watcher")
def watcher_status():
    # in-memory status only: never reads settings, so it cannot return a saved key
    return jsonify(watcher.status())

@app.get("/api/gmail")
def gmail_get():
    address = db.get_raw(get_db(), "gmail_address") or ""
    if not address:
        return jsonify(address="", connected=False)
    return jsonify(address=address, connected=alerts.gmail_password(address) is not None)
```
Copy: `get_db()` per request, `jsonify`, `db.get_raw/set_raw` for flags. `local_only` (L31-40) and the `KeyringError` handler (L135) already cover every `/api/` route. Never return secrets (booleans, Gmail address, board flags only).

**`__main__` (L407-413), keep verbatim and wrap per RESEARCH "app.py `__main__` additions":**
```python
if __name__ == "__main__":
    debug = os.environ.get("JOBHELPER_DEBUG") == "1"
    # the debug reloader runs this file twice; only the child (WERKZEUG_RUN_MAIN) starts the watcher
    if not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        watcher.start()
        autofill.start()
    app.run(host="127.0.0.1", port=8765, debug=debug)
```
Insert `_up()` already-running check BEFORE `watcher.start()`/`autofill.start()`; gate browser open on `JOBHELPER_OPEN=1`.

---

### `api/setup_state.py` (service, read-only facts)

**Analog:** `api/watcher.py` L1-47 (module style, `log`, `gmail_account`) plus RESEARCH Pattern 1 sketch (copy it).

```python
def gmail_account(conn) -> str:
    """The connected address, else "". keyring is only touched once an address row exists."""
    address = db.get_raw(conn, "gmail_address") or ""
    if not address:
        return ""
    try:
        return address if alerts.gmail_password(address) is not None else ""
    except keyring.errors.KeyringError as e:
        log.warning("Credential store unavailable: %s", type(e).__name__)
        return ""
```
Reuse: `watcher.gmail_account(conn)`, `db.cv_file_name()` (db.py:561), `db.list_answers(conn)` (db.py:405), `db.SEED_QUESTIONS` + `core.normalise` (db.py:379, 402) for seed-aware answers, `browser._executable()` (browser.py:103), `browser._signin`/`signin_open()` (browser.py:40, 149). Python 3.9: type comments / `Optional`, no `X | Y`.

---

### Watcher auth flag (service, batch)

**Analog:** `api/alerts.py:31` `class GmailAuthError(sources.SourceError)` and `api/sources.py:38` `class SourceError(Exception)`; STATUS write at `api/watcher.py:102-108`:
```python
STATUS[name] = {
    "last_poll": started,
    "ok": error is None,
    "last_ok_at": started if error is None else prev.get("last_ok_at"),
    "error": error or "; ".join(warnings) or None,
    "new": counts.get(name, 0),
}
```
Add `"auth": auth` (additive; readers use `.get("auth")`). Add `class SourceAuthError(SourceError)` in sources.py; make `GmailAuthError` subclass it. In `fetch_reed` (sources.py ~L117 `except (OSError, ...)`) catch `urllib.error.HTTPError` first for 401/403 with fixed text (never URL/headers).

---

### `api/test_setup.py` (test)

**Analog:** `api/test_gmail.py` L1-60 and L260-end. Copy the header (temp `JOBHELPER_DB`, `sys.path.insert`, `MemKeyring` + `keyring.set_keyring(MEM)`, then `import app`) and the plain-script runner:
```python
os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "boot.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
...
if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    for t in tests:
        t()
    print("ok: %d tests" % len(tests))
```
Use `app.app.test_client()`. Cases from RESEARCH: fresh DB not done; seeded answers untouched not done; typed answer done; `jobs.source` boards; auth flag only warns when `ok` false; no secret in response; skip route sets flag.

### `api/test_ui_smoke.py` (test)

**Analog:** `fresh()` L129-135. Add `db.set_raw(conn, "setup_skipped", "1")` after `db.init_db()` (use `db.connect()` as `seed_jobs` does) so the 47 `goto(BASE)` tests are not redirected; setup smoke tests clear it. FAULTS/CANNED fake pattern in the same file for `/api/setup` canned responses.

---

### `ui/src/lib/setup.ts` + `setup.test.ts` (utility, transform)

**Analog:** `ui/src/lib/sources.ts` (pure functions, `type Opts`, row object spread; `import type { ... } from '../api.ts'` with `.ts` extensions) and `sources.test.ts`:
```ts
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { checkLines, relativeTime, sourceRow } from './sources.ts'

test('checkLines uses the singular for one job', () => {
  assert.deepEqual(checkLines({ new: 1, by_source: { gmail: 1 }, errors: {} }), ['...'])
})
```
Copy: `const plural = (n, unit) => ...` style helper, status wording as a pure function (`rowView`, `badgeCount`, `needsSetup`, `progressLine`, `firstOpenId`). Add `SetupState` type to `ui/src/api.ts` (next to `SourceEntry`/`GmailState`). Run via `npm test` (`node --experimental-strip-types --test "src/**/*.test.ts"`), so no enums or parameter properties.

---

### `ui/src/router.ts` (utility, event-driven)

**Analog:** itself. Current L12-30:
```ts
export const navigate = (to: string) => {
  if (to === location.pathname) return
  history.pushState(null, '', to)
  window.dispatchEvent(new Event('navigate'))
}
export const useRoute = () => useSyncExternalStore(subscribe, () => location.pathname)
...
  e.preventDefault()
  navigate(url.pathname)
```
Change to compare `pathname + hash`, push `{ from: location.pathname }`, optional `replace`, `navigate(url.pathname + url.hash)`. Add `useHashTarget(ready)` per RESEARCH Pattern 2. `useRoute` stays pathname-only.

---

### `ui/src/App.tsx` (provider, polling)

**Analog:** itself. Copy `useJobs` shape (L28-44: `usePoll<T>` at app level, derived state, returned object) for `useSetup`:
```tsx
function useJobs() {
  const poll = usePoll<Job[]>('/api/jobs?status=new')
  ...
  return { feed, error: poll.error, refresh: poll.refresh, ...actions }
}
```
Nav badge (L66-81): extend the per-link `n`/`aria-label` logic to `to === '/setup'` with label `Setup, {n} steps to finish`; reuse `<span className="nav-badge" aria-hidden="true">`. Add `'/setup': 'Setup'` last in `PAGES` (L11-17). Focus effect (L56-60): skip when `location.hash` is set. Route switch (L84-93): add `{path === '/setup' && <Setup .../>}`; `/` renders the loading gate until the first setup response. `usePoll` (`ui/src/usePoll.ts`) returns `{data, error, loading, refresh}` and keeps last data on error; intervalMs is 2nd arg (5000 on `/setup`, 30000 elsewhere); call `refresh()` on path change.

---

### `ui/src/pages/Setup.tsx`, `SetupStep.tsx`, `BackToSetup.tsx`, `CoverLetter.tsx` (component)

**Analog:** `ui/src/components/GoogleSignin.tsx` (whole file, 40 lines):
```tsx
import { request } from '../api.ts'
import { messageFor } from '../lib/errors.ts'
const [pending, setPending] = useState(false)
const [error, setError] = useState('')
const start = async () => {
  setPending(true); setError('')
  try { await request('POST', '/api/browser/google-signin') }
  catch (e) { setError(messageFor(e, 'Could not open the sign-in window. Is the app still running? Try again.')) }
  finally { setPending(false); status.refresh() }
}
...
<section><h2>Google sign-in</h2>
<button type="button" className="btn btn-secondary" disabled={pending || open} onClick={() => void start()}>
{error && <p role="alert" className="msg-bad">{error}</p>}
```
Copy for: Skip for now (`POST /api/setup/skip`), CoverLetter save (`request('PUT','/api/settings',{cover_letter_template})`). Links: `<a className="accent-link" href onClick={onLinkClick}>` as in `App.tsx` `Placeholder`. Default exports, `.tsx` import extensions, files at or under 200 lines. Also read `GmailConnect.tsx` L1-30 for the `Field` + result `{ok,text}` pattern and `Profile.tsx` for CoverLetter placement after "Your details" (L125-126).

---

### Section ids / back link edits

Add `id` + `tabIndex={-1}` to existing headings (verified lines):
- `ui/src/pages/Profile.tsx:100` `<h2>Your CV</h2>` -> `id="your-cv"`; `:126` -> `id="your-details"`
- `ui/src/pages/Settings.tsx:91` "What to look for" (field ids `career-fields`, `location`, `reed-key` already exist)
- `ui/src/components/GmailConnect.tsx:47` -> `id="gmail"`
- `ui/src/components/GoogleSignin.tsx:~22` -> `id="google-signin"`
- `ui/src/components/QuestionsBox.tsx:47` -> `id="questions"`
Call `useHashTarget(ready)` in Settings/Profile/Queue once their fetch has loaded. Place `<BackToSetup />` first inside the page.

---

### `ui/src/index.css` (`/* Setup */` block)

**Analog:** `.nav-badge` (index.css:82-89): tokens only (`var(--space-xs)`, `var(--border-strong)`, `var(--radius-sm)`, `var(--fs-label)`, `var(--fw-semibold)`). Append new classes per UI-SPEC (`.steps`, `.step`, `.help`, `.notice-bad`, `.back-link`, `a.btn`). No new tokens.

---

### `.gitignore` / `.gitattributes`

`.gitignore` currently: `.venv/ node_modules/ api/static/ *.db __pycache__/ .DS_Store .gsd/ api/data/`. Append `dist/`. New `.gitattributes`: `*.bat text eol=crlf` and `README.txt text eol=crlf`.

## Shared Patterns

### Raw settings flags (not in DEFAULTS)
**Source:** `api/db.py:156-167` (`get_raw`, `set_raw`); `setup_skipped` and `google_signin_done` use these. `get_settings` never returns them and `PUT /api/settings` rejects them. **Apply to:** `setup_state.py`, `/api/setup/skip`, `test_ui_smoke.fresh()`.

### Error responses
`{"error": "..."}` with 4xx/5xx via `jsonify(error=...), code` (e.g. `app.py` google_signin_post). UI shows API string else a plain fallback via `messageFor(e, fallback)` (`ui/src/lib/errors.ts`). **Apply to:** skip, cover-letter save.

### No secrets in responses
`/api/watcher` comment: "never reads settings, so it cannot return a saved key". **Apply to:** `/api/setup`.

### Python 3.9 compatibility
Use `typing.Optional`/type comments (`watcher.py` `STATUS = {}  # type: Dict[str, dict]`). **Apply to:** all new Python files.

### Ponytail comments
Mark deliberate shortcuts `# ponytail: ...` (app.py:24, watcher.py:15). **Apply to:** lazy sign-in flag, `package.py`.

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| `Start.bat` | config | batch | No batch files in repo; use RESEARCH "Start.bat (sketch)" (ASCII, CRLF, `goto` labels, no delayed expansion). Needs Windows human check. |
| `README.txt` | doc | n/a | Content per D-23/D-28 (6 lines, SmartScreen hint, short folder path, data in `api/data`) |
| `package.py` | utility | file-I/O | No packaging script exists; use RESEARCH sketch (stdlib `zipfile`, exclude-based, CRLF rewrite for the two text files, keep `autofill.js` and `cover_letter.txt`) |

## Metadata

**Analog search scope:** `api/*.py`, `ui/src/{App.tsx,router.ts,usePoll.ts,lib,pages,components,index.css}`, `.gitignore`
**Files scanned:** ~25
**Pattern extraction date:** 2026-12-05
**Note:** 07-RESEARCH.md was read to line 550 of 698 (Open Questions onward not read); decisions D-25..D-30 in CONTEXT/UI-SPEC supersede the open cover-letter question.
