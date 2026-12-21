import { sourceLabel } from '../lib/jobText.ts'

// Adzuna's terms ask for a visible link back to adzuna.co.uk on every job from it, so that source is a link and the others stay plain text.
export default function SourceLabel({ source }: { source: string }) {
  if (source !== 'adzuna') return <>{sourceLabel(source)}</>
  return (
    <a className="source-credit" href="https://www.adzuna.co.uk" target="_blank" rel="noreferrer">
      Adzuna<span className="visually-hidden"> (opens in a new tab)</span>
    </a>
  )
}
