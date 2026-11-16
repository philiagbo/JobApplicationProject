import type { Job } from '../api.ts'
import JobCard from './JobCard.tsx'

export default function JobList({ jobs, limit, onMore }: { jobs: Job[]; limit: number; onMore: () => void }) {
  return (
    <>
      <ul className="job-list">
        {jobs.slice(0, limit).map((job) => (
          <li key={job.id}>
            <JobCard job={job} />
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
