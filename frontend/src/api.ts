// All calls to the backend live in this file.

import type { ErrorCode, RoastResponse, Tone } from './types'

// Once deployed, /api on our own address is passed on to the backend (functions/api).
const DEFAULT_URL = import.meta.env.DEV ? 'http://localhost:8000' : ''
const API_URL = import.meta.env.VITE_API_URL ?? DEFAULT_URL

export class ApiError extends Error {
  code: ErrorCode
  retryAt: Date | null

  constructor(code: ErrorCode, message: string, retryAt: Date | null = null) {
    super(message)
    this.code = code
    this.retryAt = retryAt
  }
}

export interface RoastRequest {
  username: string
  tone: Tone
  /** Skip saved results and read the profile again. */
  refresh: boolean
}

/** Ask for one roast in one tone. Throws an ApiError when it fails. */
export function requestRoast(
  request: RoastRequest,
  signal: AbortSignal,
): Promise<RoastResponse> {
  return callApi('/api/roasts', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
    signal,
  })
}

/** Open a saved result. Throws an ApiError when it fails. */
export function loadRoast(shareId: string, signal: AbortSignal): Promise<RoastResponse> {
  return callApi(`/api/roasts/${encodeURIComponent(shareId)}`, { signal })
}

async function callApi(path: string, init: RequestInit): Promise<RoastResponse> {
  let response: Response
  try {
    response = await fetch(API_URL + path, init)
  } catch (error) {
    if (init.signal?.aborted) throw error
    throw new ApiError('network', 'Check your connection and try again.')
  }

  // A proxy in front of the API may answer with something that isn't JSON.
  const body = await response.json().catch(() => null)
  if (response.ok && body) return body
  if (body?.code) {
    throw new ApiError(body.code, body.message, body.retry_at ? new Date(body.retry_at) : null)
  }
  throw new ApiError('unknown', `The server answered with status ${response.status}.`)
}

/** Free hosting puts an idle server to sleep. Call this early to wake it up. */
export function wakeServer(): void {
  fetch(`${API_URL}/api/health`).catch(() => {
    // If it is really down, the roast request will report it.
  })
}
