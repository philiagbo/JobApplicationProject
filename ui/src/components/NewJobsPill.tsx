// Always rendered so the live region exists before the first announcement.
export default function NewJobsPill({ count, onShow }: { count: number; onShow: () => void }) {
  return (
    <div className="pill-region" role="status">
      {count > 0 && (
        <button type="button" className="btn btn-accent" onClick={onShow}>
          {count === 1 ? '1 new job' : `${count} new jobs`}
        </button>
      )}
    </div>
  )
}
