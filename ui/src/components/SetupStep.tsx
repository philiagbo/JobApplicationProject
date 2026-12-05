import type { SetupState, SetupStepState } from '../api.ts'
import { BOARDS, HELP } from '../lib/setupSteps.ts'
import type { Part } from '../lib/setupSteps.ts'
import { rowView } from '../lib/setup.ts'
import { onLinkClick } from '../router.ts'

export function Ext({ href, children }: { href: string; children: string }) {
  return (
    <a className="accent-link" href={href} target="_blank" rel="noopener noreferrer">
      <span>
        {children}
        <span aria-hidden="true"> ↗</span>
        <span className="visually-hidden"> (opens in a new tab)</span>
      </span>
    </a>
  )
}

function Items({ items, address }: { items: Part[][]; address: string }) {
  return (
    <ol className="help">
      {items.map((parts, i) => (
        <li key={i}>
          {parts.map((p, j) => (typeof p === 'string' ? p.replaceAll('{address}', address) : <Ext key={j} href={p.href}>{p.text}</Ext>))}
        </li>
      ))}
    </ol>
  )
}

// One row: summary (glyph, title, status, tag) and the numbered help. `open` only seeds the row; the person's clicks decide after that.
export default function SetupStep({ step, setup, n, open }: { step: SetupStepState; setup: SetupState; n: number; open: boolean }) {
  const v = rowView(step, setup)
  const h = HELP[step.id]
  const address = setup.gmail_address || 'your Gmail address'
  const state = step.warning ? 'is-warn' : step.done ? 'is-done' : 'is-todo'
  const lead = h.lead && (step.id === 'alerts' && !setup.gmail_address ? 'Connect Gmail first (step 4). ' : '') + h.lead.replaceAll('{address}', address)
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
          <a
            className={`btn ${v.strong ? 'btn-strong' : 'btn-secondary'}`}
            href={v.to}
            data-from="/setup"
            onClick={onLinkClick}
            aria-label={`${h.goLabel}: ${v.title}`}
          >
            {h.goLabel}
          </a>
        </div>
      </details>
    </li>
  )
}
