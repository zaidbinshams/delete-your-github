import { useEffect, useRef, useState } from 'react'
import { ApiError, requestRoast, wakeServer } from '../api'
import ErrorPanel from '../components/ErrorPanel'
import Layout from '../components/Layout'
import LoadingPanel from '../components/LoadingPanel'
import ResultView from '../components/ResultView'
import RoastForm from '../components/RoastForm'
import ShareBar from '../components/ShareBar'
import type { ErrorCode, RoastResponse, Tone } from '../types'

// The page is always in exactly one of these states.
type State =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'failed'; error: ApiError; username: string; tone: Tone }
  | { status: 'done'; result: RoastResponse }

const USERNAME_ERRORS: ErrorCode[] = ['invalid_username', 'user_not_found', 'not_a_user']

export default function HomePage() {
  const [state, setState] = useState<State>({ status: 'idle' })
  const [isFormOpen, setIsFormOpen] = useState(true)
  const request = useRef<AbortController | null>(null)

  useEffect(() => {
    wakeServer()
    return () => request.current?.abort()
  }, [])

  async function roast(username: string, tone: Tone) {
    const controller = new AbortController()
    request.current = controller
    setState({ status: 'loading' })
    try {
      const result = await requestRoast(username, tone, controller.signal)
      setState({ status: 'done', result })
      setIsFormOpen(false)
    } catch (error) {
      if (controller.signal.aborted) return
      const apiError =
        error instanceof ApiError ? error : new ApiError('unknown', 'Please try again.')
      setState({ status: 'failed', error: apiError, username, tone })
    }
  }

  function cancel() {
    request.current?.abort()
    setState({ status: 'idle' })
  }

  const isUsernameError =
    state.status === 'failed' && USERNAME_ERRORS.includes(state.error.code)

  return (
    <Layout>
      <RoastForm
        isLoading={state.status === 'loading'}
        usernameError={isUsernameError ? state.error.message : null}
        isCollapsed={state.status === 'done' && !isFormOpen}
        onExpand={() => setIsFormOpen(true)}
        onSubmit={roast}
      />

      {state.status === 'loading' && <LoadingPanel onCancel={cancel} />}
      {state.status === 'failed' && !isUsernameError && (
        <ErrorPanel error={state.error} onRetry={() => roast(state.username, state.tone)} />
      )}
      {state.status === 'done' && (
        <ResultView
          result={state.result}
          isNew
          actions={<ShareBar shareId={state.result.share_id} />}
        />
      )}
    </Layout>
  )
}
