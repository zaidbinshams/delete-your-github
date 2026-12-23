import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError, loadRoast } from '../api'
import ErrorPanel from '../components/ErrorPanel'
import Layout from '../components/Layout'
import ResultView from '../components/ResultView'
import ShareBar from '../components/ShareBar'
import type { RoastResponse } from '../types'

type State =
  | { status: 'loading' }
  | { status: 'failed'; error: ApiError }
  | { status: 'done'; result: RoastResponse }

const SITE_TITLE = 'Delete Your GitHub'

/** A saved result, opened through its share link. */
export default function SharedPage() {
  const { shareId = '' } = useParams()
  const [state, setState] = useState<State>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    loadRoast(shareId, controller.signal)
      .then((result) => setState({ status: 'done', result }))
      .catch((error) => {
        if (controller.signal.aborted) return
        const apiError =
          error instanceof ApiError ? error : new ApiError('unknown', 'Please try again.')
        setState({ status: 'failed', error: apiError })
      })
    return () => controller.abort()
  }, [shareId, attempt])

  function retry() {
    setState({ status: 'loading' })
    setAttempt(attempt + 1)
  }

  const login = state.status === 'done' ? state.result.signals.profile.login : null
  useEffect(() => {
    if (login) document.title = `${login}, reviewed – ${SITE_TITLE}`
    return () => {
      document.title = SITE_TITLE
    }
  }, [login])

  const isMissing = state.status === 'failed' && state.error.code === 'roast_not_found'
  return (
    <Layout>
      <Link to="/" className="form-bar">
        <span>{isMissing ? 'There is no result at this link' : "This is someone's saved review"}</span>
        <span className="form-bar-action">Roast a profile</span>
      </Link>

      {state.status === 'loading' && (
        <p className="panel" role="status">
          Opening the review. If the server was asleep, this takes about a minute.
        </p>
      )}
      {state.status === 'failed' && !isMissing && (
        <ErrorPanel error={state.error} onRetry={retry} />
      )}
      {state.status === 'done' && (
        <ResultView result={state.result} actions={<ShareBar shareId={shareId} />} />
      )}
    </Layout>
  )
}
