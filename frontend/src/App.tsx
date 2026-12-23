import { useEffect, useState } from 'react'
import { checkHealth } from './api'

type ApiStatus = 'checking' | 'online' | 'offline'

const STATUS_TEXT: Record<ApiStatus, string> = {
  checking: 'Checking the API…',
  online: 'API is online',
  offline: 'API is offline. Is the backend running?',
}

export default function App() {
  const [status, setStatus] = useState<ApiStatus>('checking')

  useEffect(() => {
    checkHealth().then((ok) => setStatus(ok ? 'online' : 'offline'))
  }, [])

  return (
    <main>
      <h1>Delete Your GitHub</h1>
      <p>A recruiter-style review of your GitHub profile. Funny, but useful.</p>
      <p className={`status status-${status}`} role="status">
        {STATUS_TEXT[status]}
      </p>
    </main>
  )
}
