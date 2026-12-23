import { useState } from 'react'

export default function ShareBar({ shareId }: { shareId: string | null }) {
  const [message, setMessage] = useState('')

  if (!shareId) {
    return <p className="note">This review could not be saved, so it has no link to share.</p>
  }

  const link = `${window.location.origin}/r/${shareId}`

  async function copy() {
    try {
      await navigator.clipboard.writeText(link)
      setMessage('Copied')
    } catch {
      // Some browsers refuse. The link is visible, so it can be copied by hand.
      setMessage('Select the link and copy it')
    }
  }

  return (
    <div className="share">
      <a href={link}>{link.replace(/^https?:\/\//, '')}</a>
      <button type="button" className="quiet-button" onClick={copy}>
        Copy link
      </button>
      <span className="muted" role="status">
        {message}
      </span>
    </div>
  )
}
