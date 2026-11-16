import type { Job } from '../api.ts'
import JobCard from './JobCard.tsx'

export default function JobList({ jobs, limit, onMore, onUpdated }: { jobs: Job[]; limit: number; onMore: () => void; onUpdated: (job: Job) => void }) {
  return (
    <>
      <ul className="job-list">
        {jobs.slice(0, limit).map((job) => (
          <li key={job.id}>
            <JobCard job={job} onUpdated={onUpdated} />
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
