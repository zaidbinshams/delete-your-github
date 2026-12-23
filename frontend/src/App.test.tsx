import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import { RESULT } from './test-data'

const fetchMock = vi.fn<typeof fetch>()

/** What the fake server does when a roast is requested. */
let answerRoast: (init: RequestInit) => Promise<Response>

beforeEach(() => {
  fetchMock.mockReset()
  fetchMock.mockImplementation((url, init) =>
    String(url).endsWith('/api/health')
      ? Promise.resolve(Response.json({ status: 'ok' }))
      : answerRoast(init!),
  )
  vi.stubGlobal('fetch', fetchMock)
  window.history.replaceState(null, '', '/')
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function roastRequests(): unknown[] {
  return fetchMock.mock.calls
    .filter(([url]) => String(url).endsWith('/api/roasts'))
    .map(([, init]) => JSON.parse(String(init?.body)))
}

function submit(username: string) {
  fireEvent.change(screen.getByLabelText(/GitHub username/), { target: { value: username } })
  fireEvent.click(screen.getByRole('button', { name: 'Roast this profile' }))
}

function failWith(status: number, body: object) {
  answerRoast = async () => Response.json(body, { status })
}

test('sends one request with only the chosen tone, then shows the result', async () => {
  answerRoast = async () => Response.json(RESULT)
  render(<App />)

  fireEvent.click(screen.getByLabelText(/Savage/))
  submit(' octocat ')

  await screen.findByRole('heading', { name: /review of sam/ })
  expect(roastRequests()).toEqual([{ username: 'octocat', tone: 'savage', refresh: false }])
})

test('honest is the default tone', async () => {
  answerRoast = async () => Response.json(RESULT)
  render(<App />)

  submit('octocat')

  await screen.findByRole('heading', { name: /review of sam/ })
  expect(roastRequests()).toEqual([{ username: 'octocat', tone: 'honest', refresh: false }])
})

test('the form shrinks after a result and opens again with the same input', async () => {
  answerRoast = async () => Response.json(RESULT)
  render(<App />)
  fireEvent.click(screen.getByLabelText(/Savage/))
  submit('octocat')
  await screen.findByRole('heading', { name: /review of sam/ })
  expect(screen.queryByLabelText(/GitHub username/)).toBeNull()

  fireEvent.click(screen.getByRole('button', { name: /Roast another profile/ }))

  const input = screen.getByLabelText<HTMLInputElement>(/GitHub username/)
  expect(input.value).toBe('octocat')
  expect(document.activeElement).toBe(input)
  expect(screen.getByLabelText<HTMLInputElement>(/Savage/).checked).toBe(true)
  expect(screen.getByRole('heading', { name: /review of sam/ })).toBeTruthy()
})

test('a wrong username is reported at the field, which gets the focus', async () => {
  failWith(404, { code: 'user_not_found', message: 'No such user.', retry_at: null })
  render(<App />)

  submit('nobody')

  await screen.findByText('No such user.')
  const input = screen.getByLabelText(/GitHub username/)
  expect(document.activeElement).toBe(input)
  expect(input.getAttribute('aria-invalid')).toBe('true')
  expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull()
})

test('other errors can be retried with the same input', async () => {
  failWith(503, { code: 'ai_unavailable', message: 'Busy.', retry_at: null })
  render(<App />)
  submit('octocat')
  await screen.findByText('The AI is busy')

  answerRoast = async () => Response.json(RESULT)
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

  await screen.findByRole('heading', { name: /review of sam/ })
  const [first, second] = roastRequests()
  expect(second).toEqual(first)
})

test('a blocked region is explained without offering a retry', async () => {
  failWith(451, { code: 'region_blocked', message: 'Not offered there.', retry_at: null })
  render(<App />)

  submit('octocat')

  await screen.findByText('Not available in your region')
  expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull()
})

test('explains when the server cannot be reached', async () => {
  answerRoast = () => Promise.reject(new TypeError('Failed to fetch'))
  render(<App />)

  submit('octocat')

  await screen.findByText("Can't reach the server")
})

test('survives an answer that is not JSON', async () => {
  answerRoast = async () => new Response('<html>Bad gateway</html>', { status: 502 })
  render(<App />)

  submit('octocat')

  await screen.findByText('The server answered with status 502.')
})

test('cancel stops waiting and shows no error', async () => {
  let signal: AbortSignal | null | undefined
  answerRoast = (init) => {
    signal = init.signal
    return new Promise((_, reject) => {
      signal?.addEventListener('abort', () => reject(signal?.reason))
    })
  }
  render(<App />)
  submit('octocat')

  fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }))

  expect(signal?.aborted).toBe(true)
  await screen.findByRole('button', { name: 'Roast this profile' })
  expect(screen.queryByRole('alert')).toBeNull()
})

// --- Share links ---

function openPage(path: string) {
  window.history.replaceState(null, '', path)
  render(<App />)
}

test('a new result offers a link that can be copied', async () => {
  const writeText = vi.fn(async () => {})
  vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } })
  answerRoast = async () => Response.json(RESULT)
  render(<App />)
  submit('octocat')

  fireEvent.click(await screen.findByRole('button', { name: 'Copy link' }))

  await screen.findByText('Copied')
  expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/r/abc123`)
})

test('says so when a result could not be saved', async () => {
  answerRoast = async () => Response.json({ ...RESULT, share_id: null })
  render(<App />)

  submit('octocat')

  await screen.findByText(/has no link to share/)
  expect(screen.queryByRole('button', { name: 'Copy link' })).toBeNull()
})

test('a share link opens the saved result without asking for a new roast', async () => {
  answerRoast = async () => Response.json(RESULT)

  openPage('/r/abc123')

  await screen.findByRole('heading', { name: /review of sam/ })
  expect(roastRequests()).toEqual([])
  expect(fetchMock.mock.calls.map(([url]) => String(url))).toContainEqual(
    expect.stringMatching(/\/api\/roasts\/abc123$/),
  )
  expect(document.title).toContain('sam')
})

test('an unknown share link points to the form', async () => {
  failWith(404, { code: 'roast_not_found', message: 'Not there.', retry_at: null })

  openPage('/r/nope')

  fireEvent.click(await screen.findByText('There is no result at this link'))
  expect(await screen.findByLabelText(/GitHub username/)).toBeTruthy()
})

test('a share link can be retried when the server fails', async () => {
  failWith(503, { code: 'storage_unavailable', message: 'Down.', retry_at: null })
  openPage('/r/abc123')
  const retry = await screen.findByRole('button', { name: 'Try again' })

  answerRoast = async () => Response.json(RESULT)
  fireEvent.click(retry)

  await screen.findByRole('heading', { name: /review of sam/ })
})

// --- Saved results and re-roasting ---

test('a saved result says so, and can be roasted again with fresh data', async () => {
  answerRoast = async () => Response.json({ ...RESULT, is_cached: true })
  render(<App />)
  fireEvent.click(screen.getByLabelText(/Savage/))
  submit('octocat')
  await screen.findByText(/Saved review from/)

  answerRoast = async () => Response.json(RESULT)
  fireEvent.click(screen.getByRole('button', { name: 'Re-roast' }))

  await screen.findByText(/Want another take/)
  expect(roastRequests()).toEqual([
    { username: 'octocat', tone: 'savage', refresh: false },
    { username: 'octocat', tone: 'savage', refresh: true },
  ])
})

test('retrying a failed re-roast still asks for fresh data', async () => {
  answerRoast = async () => Response.json(RESULT)
  render(<App />)
  submit('octocat')
  const reroast = await screen.findByRole('button', { name: 'Re-roast' })
  failWith(503, { code: 'ai_unavailable', message: 'Busy.', retry_at: null })
  fireEvent.click(reroast)

  fireEvent.click(await screen.findByRole('button', { name: 'Try again' }))

  await screen.findByRole('button', { name: 'Try again' })
  expect(roastRequests().at(-1)).toEqual({ username: 'octocat', tone: 'honest', refresh: true })
})

test('the visitor limit says when to come back', async () => {
  const retry_at = new Date(2026, 0, 1, 15, 45).toISOString()
  failWith(429, { code: 'too_many_requests', message: 'Too many.', retry_at })
  render(<App />)

  submit('octocat')

  await screen.findByText('Easy on the roasts')
  expect(screen.getByText(/You can try again at .*45/)).toBeTruthy()
})

test('a shared page has no re-roast button', async () => {
  answerRoast = async () => Response.json(RESULT)

  openPage('/r/abc123')

  await screen.findByRole('heading', { name: /review of sam/ })
  expect(screen.queryByRole('button', { name: 'Re-roast' })).toBeNull()
})
