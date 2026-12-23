import type { ApiError } from '../api'
import type { ErrorCode } from '../types'

const TITLES: Partial<Record<ErrorCode, string>> = {
  github_rate_limited: "We've asked GitHub too many questions",
  github_unavailable: "GitHub isn't answering",
  ai_quota_reached: 'Out of roasts for today',
  ai_unavailable: 'The AI is busy',
  too_many_requests: 'Easy on the roasts',
  storage_unavailable: "Can't open saved results",
  network: "Can't reach the server",
  region_blocked: 'Not available in your region',
}

interface Props {
  error: ApiError
  onRetry: () => void
}

export default function ErrorPanel({ error, onRetry }: Props) {
  const time = error.retryAt?.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
  return (
    <section className="panel error" role="alert">
      <div>
        <p className="panel-title">{TITLES[error.code] ?? 'Something went wrong'}</p>
        <p>
          {error.message}
          {time && ` You can try again at ${time}.`}
        </p>
      </div>
      {error.code !== 'region_blocked' && (
        <button type="button" className="quiet-button" onClick={onRetry}>
          Try again
        </button>
      )}
    </section>
  )
}
