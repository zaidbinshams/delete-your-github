import { useEffect, useState } from 'react'

const SLOW_AFTER_SECONDS = 25

export default function LoadingPanel({ onCancel }: { onCancel: () => void }) {
  const [seconds, setSeconds] = useState(0)

  useEffect(() => {
    const startedAt = Date.now()
    const timer = setInterval(
      () => setSeconds(Math.floor((Date.now() - startedAt) / 1000)),
      1000,
    )
    return () => clearInterval(timer)
  }, [])

  const isSlow = seconds >= SLOW_AFTER_SECONDS
  return (
    <section className="panel loading">
      <div>
        {/* Only this part is read out by screen readers, not the ticking clock. */}
        <p className="panel-title" role="status">
          {isSlow ? 'Still going' : 'Reading the profile and writing the review'}
        </p>
        <p>
          {isSlow
            ? 'The free AI models are busy, so this can take a minute or two.'
            : 'This usually takes 10 to 30 seconds.'}
        </p>
      </div>
      <span className="clock" aria-hidden="true">
        {seconds}s
      </span>
      <button type="button" className="quiet-button" onClick={onCancel}>
        Cancel
      </button>
    </section>
  )
}
