import type { RoastResponse } from '../types'

const TIME = { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' } as const

interface Props {
  result: RoastResponse
  onReroast: () => void
}

/** Offers a new review, and says so when this one was saved earlier. */
export default function ReroastBar({ result, onReroast }: Props) {
  const written = new Date(result.created_at).toLocaleString(undefined, TIME)
  return (
    <p className="reroast">
      {result.is_cached
        ? `Saved review from ${written}. Changed your profile since?`
        : 'Want another take, or fixed something?'}{' '}
      <button type="button" className="link-button" onClick={onReroast}>
        Re-roast
      </button>
    </p>
  )
}
