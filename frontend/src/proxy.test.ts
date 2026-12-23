// @vitest-environment node
// Tests for functions/api/[[path]].ts. They live here because Cloudflare would treat
// every file inside functions/ as part of the website.
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { onRequest } from '../functions/api/[[path]]'

const env = { BACKEND_URL: 'https://backend.example', PROXY_SECRET: 'test-secret' }
const backend = vi.fn<typeof fetch>()

beforeEach(() => {
  backend.mockReset()
  backend.mockImplementation(async () => Response.json({ ok: true }))
  vi.stubGlobal('fetch', backend)
})
afterEach(() => {
  vi.unstubAllGlobals()
})

function visit(country: string | null | undefined, init?: RequestInit) {
  const request = new Request('https://site.example/api/roasts?a=1', init)
  return onRequest({ request: Object.assign(request, { cf: { country } }), env })
}

test.each(['DE', 'FR', 'NO', 'CH', 'GB', 'RE', 'T1', 'XX', null, undefined])(
  'does not contact the backend for visitors from %s',
  async (country) => {
    const response = await visit(country)

    expect(response.status).toBe(451)
    expect((await response.json()).code).toBe('region_blocked')
    expect(backend).not.toHaveBeenCalled()
  },
)

test.each(['IN', 'US', 'BR'])('serves visitors from %s', async (country) => {
  expect((await visit(country)).status).toBe(200)
})

test('passes the request on with the secret', async () => {
  await visit('IN', { method: 'POST', body: '{"username":"sam"}' })

  const [url, init] = backend.mock.calls[0]
  expect(String(url)).toBe('https://backend.example/api/roasts?a=1')
  expect(init?.method).toBe('POST')
  expect(init?.body).toBe('{"username":"sam"}')
  expect(new Headers(init?.headers).get('X-Proxy-Secret')).toBe('test-secret')
})

test('passes on the address Cloudflare saw, not one the visitor made up', async () => {
  await visit('IN', {
    headers: { 'CF-Connecting-IP': '203.0.113.7', 'X-Visitor-IP': '1.2.3.4' },
  })

  const headers = new Headers(backend.mock.calls[0][1]?.headers)
  expect(headers.get('X-Visitor-IP')).toBe('203.0.113.7')
})

test('passes backend errors through unchanged', async () => {
  backend.mockResolvedValue(Response.json({ code: 'user_not_found' }, { status: 404 }))

  const response = await visit('IN')

  expect(response.status).toBe(404)
  expect(await response.json()).toEqual({ code: 'user_not_found' })
})

test('reports a backend that does not answer', async () => {
  backend.mockRejectedValue(new TypeError('connection refused'))

  const response = await visit('IN')

  expect(response.status).toBe(502)
  expect((await response.json()).code).toBe('network')
})
