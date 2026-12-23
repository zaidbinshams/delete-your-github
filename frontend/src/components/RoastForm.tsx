import { type FormEvent, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import type { Tone } from '../types'

const TONES: { value: Tone; label: string; hint: string }[] = [
  { value: 'gentle', label: 'Gentle', hint: 'A kind mentor' },
  { value: 'honest', label: 'Honest', hint: 'A blunt friend in tech' },
  { value: 'savage', label: 'Savage', hint: 'A full comedy roast' },
  { value: 'recruiter', label: 'Recruiter', hint: 'Has 200 tabs open' },
]

interface Props {
  isLoading: boolean
  /** A problem with the username itself, shown next to the field. */
  usernameError: string | null
  /** Shown as one line, so that the result gets the attention. */
  isCollapsed: boolean
  onExpand: () => void
  onSubmit: (username: string, tone: Tone) => void
}

export default function RoastForm(props: Props) {
  const { isLoading, usernameError, isCollapsed, onExpand, onSubmit } = props
  const [username, setUsername] = useState('')
  const [tone, setTone] = useState<Tone>('honest')
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (usernameError) input.current?.focus()
  }, [usernameError])

  function expand() {
    // Draw the form right away, so that there is a field to put the cursor in.
    flushSync(onExpand)
    input.current?.focus()
    input.current?.select()
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    onSubmit(username.trim(), tone)
  }

  if (isCollapsed) {
    return (
      <button type="button" className="form-bar" onClick={expand}>
        <span>Roast another profile, or change the tone</span>
        <span className="form-bar-action">Open form</span>
      </button>
    )
  }

  return (
    <form className="roast-form" onSubmit={handleSubmit}>
      <fieldset className="zone-row" disabled={isLoading}>
        <label htmlFor="username">GitHub username or profile URL</label>
        <input
          ref={input}
          id="username"
          type="text"
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          placeholder="your-username"
          required
          pattern=".*\S.*"
          title="Enter a GitHub username"
          maxLength={200}
          autoCapitalize="none"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          aria-invalid={usernameError !== null}
          aria-describedby={usernameError ? 'username-error' : undefined}
        />
        {usernameError && (
          <p id="username-error" className="field-error" role="alert">
            {usernameError}
          </p>
        )}
      </fieldset>

      <fieldset className="zone-row" disabled={isLoading}>
        <legend>How much can you take?</legend>
        <div className="tones">
          {TONES.map(({ value, label, hint }) => (
            <label key={value} className="tone">
              <input
                type="radio"
                name="tone"
                value={value}
                checked={tone === value}
                onChange={() => setTone(value)}
              />
              <span className="tone-label">{label}</span>
              <span className="tone-hint">{hint}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="zone-row zone-submit">
        <p>Once you read a roast, you can't unread it.</p>
        <button type="submit" className="danger-button" disabled={isLoading}>
          {isLoading ? 'Roasting…' : 'Roast this profile'}
        </button>
      </div>
    </form>
  )
}
