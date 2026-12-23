import { useEffect, useRef, useState } from 'react'
import { ApiError, requestRoast, type RoastRequest, wakeServer } from '../api'
import ErrorPanel from '../components/ErrorPanel'
import Layout from '../components/Layout'
import LoadingPanel from '../components/LoadingPanel'
import ReroastBar from '../components/ReroastBar'
import ResultView from '../components/ResultView'
import RoastForm from '../components/RoastForm'
import ShareBar from '../components/ShareBar'
import type { ErrorCode, RoastResponse } from '../types'

// The page is always in exactly one of these states.
type State =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'failed'; error: ApiError; request: RoastRequest }
  | { status: 'done'; result: RoastResponse; request: RoastRequest }

const USERNAME_ERRORS: ErrorCode[] = ['invalid_username', 'user_not_found', 'not_a_user']

export default function HomePage() {
  const [state, setState] = useState<State>({ status: 'idle' })
  const [isFormOpen, setIsFormOpen] = useState(true)
  const controller = useRef<AbortController | null>(null)

  useEffect(() => {
    wakeServer()
    return () => controller.current?.abort()
  }, [])

  async function roast(request: RoastRequest) {
    const current = new AbortController()
    controller.current = current
    setState({ status: 'loading' })
    try {
      const result = await requestRoast(request, current.signal)
      setState({ status: 'done', result, request })
      setIsFormOpen(false)
    } catch (error) {
      if (current.signal.aborted) return
      const apiError =
        error instanceof ApiError ? error : new ApiError('unknown', 'Please try again.')
      setState({ status: 'failed', error: apiError, request })
    }
  }

  function cancel() {
    controller.current?.abort()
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
        onSubmit={(username, tone) => roast({ username, tone, refresh: false })}
      />

      {state.status === 'loading' && <LoadingPanel onCancel={cancel} />}
      {state.status === 'failed' && !isUsernameError && (
        <ErrorPanel error={state.error} onRetry={() => roast(state.request)} />
      )}
      {state.status === 'done' && (
        <ResultView
          result={state.result}
          isNew
          actions={
            <>
              <ShareBar shareId={state.result.share_id} />
              <ReroastBar
                result={state.result}
                onReroast={() => roast({ ...state.request, refresh: true })}
              />
            </>
          }
        />
      )}
    </Layout>
  )
}
