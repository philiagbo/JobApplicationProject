import { useEffect, useRef, useState } from 'react'

// One 5 s toast. The timer pauses while hovered, focused or undoing; Undo is always a real button.
export default function UndoToast({ text, undoing, onUndo, onClose }: { text: string; undoing?: boolean; onUndo?: () => void; onClose: () => void }) {
  const [hovered, setHovered] = useState(false)
  const [focused, setFocused] = useState(false)
  const remaining = useRef(5000)
  const paused = hovered || focused || !!undoing

  useEffect(() => {
    if (paused) return
    const start = Date.now()
    const timer: ReturnType<typeof setTimeout> = setTimeout(onClose, remaining.current)
    return () => {
      clearTimeout(timer)
      remaining.current -= Date.now() - start
    }
  }, [paused, onClose])

  return (
    <div
      className="toast"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setFocused(false)
      }}
    >
      <span className="toast-text">{text}</span>
      {onUndo && (
        <button type="button" className="btn btn-secondary" disabled={undoing} onClick={onUndo}>
          {undoing ? 'Undoing…' : 'Undo'}
        </button>
      )}
    </div>
  )
}
