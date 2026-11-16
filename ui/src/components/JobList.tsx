import type { Job } from '../api.ts'
import JobCard from './JobCard.tsx'

type Props = {
  jobs: Job[]
  limit: number
  onMore: () => void
  onUpdated: (job: Job) => void
  onAction: (job: Job, action: 'dismiss' | 'queue') => void
  errors: Record<number, string>
  leaving: Set<number>
}

export default function JobList({ jobs, limit, onMore, onUpdated, onAction, errors, leaving }: Props) {
  return (
    <>
      <ul className="job-list">
        {jobs.slice(0, limit).map((job) => (
          <li key={job.id} className={leaving.has(job.id) ? 'job-row is-leaving' : 'job-row'}>
            <div>
              <JobCard job={job} onUpdated={onUpdated} onAction={onAction} error={errors[job.id]} />
            </div>
          </li>
        ))}
      </ul>
      {jobs.length > limit && (
        <button type="button" className="btn btn-secondary" onClick={onMore}>
          Show 50 more jobs
        </button>
      )}
    </>
  )
}
