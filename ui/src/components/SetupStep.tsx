import { request } from '../api.ts'
import type { SetupState, SetupStepState } from '../api.ts'
import { ADZUNA_ANSWERS, ADZUNA_REST, BOARDS, HELP } from '../lib/setupSteps.ts'
import type { Part } from '../lib/setupSteps.ts'
import { rowView } from '../lib/setup.ts'
import { onLinkClick } from '../router.ts'
import AdzunaConnect from './AdzunaConnect.tsx'

// Posts to the server so the page opens in the person's own browser: Google refuses sign-in in the job window. A failed post still opens a tab.
export function Ext({ href, children }: { href: string; children: string }) {
  return (
    <a
      className="accent-link"
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      onClick={(e) => {
        e.preventDefault()
        void request('POST', '/api/open-own', { url: href }).catch(() => window.open(href, '_blank', 'noopener,noreferrer'))
      }}
    >
      <span>
        {children}
        <span aria-hidden="true"> ↗</span>
        <span className="visually-hidden"> (opens in your own browser)</span>
      </span>
    </a>
  )
}

function Items({ items, address, start }: { items: Part[][]; address: string; start?: number }) {
  return (
    <ol className="help" start={start}>
      {items.map((parts, i) => (
        <li key={i}>
          {parts.map((p, j) => (typeof p === 'string' ? p.replaceAll('{address}', address) : <Ext key={j} href={p.href}>{p.text}</Ext>))}
        </li>
      ))}
    </ol>
  )
}

// One row: summary (glyph, title, status, tag) and the numbered help. `open` only seeds the row; the person's clicks decide after that.
export default function SetupStep({ step, setup, n, open, onRefresh }: { step: SetupStepState; setup: SetupState; n: number; open: boolean; onRefresh: () => void }) {
  const v = rowView(step, setup)
  const h = HELP[step.id]
  const address = setup.gmail_address || 'your Gmail address'
  const state = step.warning ? 'is-warn' : step.done ? 'is-done' : 'is-todo'
  const lead = h.lead && (step.id === 'alerts' && !setup.gmail_address ? 'Connect Gmail first (step 5). ' : '') + h.lead.replaceAll('{address}', address)
  return (
    <li>
      <details className="step" open={open}>
        <summary>
          <span className={`step-glyph ${state}`} aria-hidden="true">{v.glyph}</span>
          <div>
            <span className="step-title">
              <span className="visually-hidden">{v.prefix}</span>
              <span aria-hidden="true">{n}. </span>
              {v.title}
            </span>
            <span className={`step-status ${state}`}>{v.status}</span>
          </div>
          <span className="step-tag">{step.required ? 'Required' : 'Optional'}</span>
          <span className="step-chevron" aria-hidden="true">▾</span>
        </summary>
        <div className="step-body">
          {step.warning && h.warnLead && <p>{h.warnLead}</p>}
          {lead && <p>{lead}</p>}
          {h.items.length > 0 && <Items items={h.items} address={address} />}
          {step.id === 'adzuna' && (
            <>
              <table className="answers">
                <caption className="visually-hidden">What to choose on Adzuna's sign-up form</caption>
                <thead>
                  <tr>
                    <th scope="col">Adzuna asks</th>
                    <th scope="col">Choose</th>
                  </tr>
                </thead>
                <tbody>
                  {ADZUNA_ANSWERS.map(([asks, choose]) => (
                    <tr key={asks}>
                      <th scope="row">{asks}</th>
                      <td>{choose}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Items items={ADZUNA_REST} address={address} start={3} />
            </>
          )}
          {step.id === 'alerts' && (
            <ul className="steps">
              {BOARDS.map((b) => (
                <li key={b.id}>
                  <p className="board-line">
                    <strong>{b.name}</strong>: <span aria-hidden="true">{step.boards?.[b.id] ? '✓' : '○'}</span> {step.boards?.[b.id] ? 'Alerts arriving' : 'Nothing yet'}
                  </p>
                  <Ext href={b.href}>{`Open ${b.name}`}</Ext>
                  <Items items={b.items} address={address} />
                </li>
              ))}
            </ul>
          )}
          {h.hint && <p className="hint">{h.hint}</p>}
          {step.id === 'adzuna' ? (
            <AdzunaConnect onChange={(connected) => connected !== step.done && onRefresh()} />
          ) : (
            <a
              className={`btn ${v.strong ? 'btn-strong' : 'btn-secondary'}`}
              href={v.to}
              data-from="/setup"
              onClick={onLinkClick}
              aria-label={`${h.goLabel}: ${v.title}`}
            >
              {h.goLabel}
            </a>
          )}
        </div>
      </details>
    </li>
  )
}
