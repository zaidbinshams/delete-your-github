// Runs on Cloudflare for every request to /api/... and passes it on to the backend.
//
// It has three jobs:
// 1. Turn away visitors from regions where Google's terms don't allow the free Gemini
//    tier: https://ai.google.dev/gemini-api/terms
// 2. Add a secret, so the backend can refuse requests that try to go around this check.
// 3. Pass on the visitor's address, so the backend can limit new roasts per visitor.

interface Env {
  /** Such as https://my-service.onrender.com */
  BACKEND_URL: string
  PROXY_SECRET: string
}

interface Context {
  request: Request & { cf?: { country?: string | null } }
  env: Env
}

const BLOCKED_COUNTRIES = new Set([
  // European Union
  ...['AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU', 'IE'],
  ...['IT', 'LV', 'LT', 'LU', 'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE'],
  // EU regions that have their own country code
  ...['AX', 'GF', 'GP', 'MF', 'MQ', 'RE', 'YT'],
  // The rest of the European Economic Area, then Switzerland and the United Kingdom
  ...['IS', 'LI', 'NO', 'CH', 'GB'],
  // Cloudflare's codes for "unknown" and the Tor network: we can't tell, so we don't serve
  ...['XX', 'T1'],
])

function errorResponse(status: number, code: string, message: string): Response {
  return Response.json({ code, message, retry_at: null }, { status })
}

export async function onRequest({ request, env }: Context): Promise<Response> {
  const country = request.cf?.country ?? 'XX'
  if (BLOCKED_COUNTRIES.has(country)) {
    return errorResponse(
      451, // "Unavailable for legal reasons"
      'region_blocked',
      "This demo uses Google's free AI tier, which may not be offered in the EEA, " +
        'Switzerland or the UK.',
    )
  }

  const { pathname, search } = new URL(request.url)
  const hasBody = request.method !== 'GET' && request.method !== 'HEAD'
  try {
    const response = await fetch(new URL(pathname + search, env.BACKEND_URL), {
      method: request.method,
      headers: {
        'Content-Type': request.headers.get('Content-Type') ?? 'application/json',
        'X-Proxy-Secret': env.PROXY_SECRET,
        // For the limit per visitor. Cloudflare sets this one, so it can't be faked.
        'X-Visitor-IP': request.headers.get('CF-Connecting-IP') ?? 'unknown',
      },
      body: hasBody ? await request.text() : undefined,
    })
    return new Response(response.body, {
      status: response.status,
      headers: {
        'Content-Type': response.headers.get('Content-Type') ?? 'application/json',
        'Cache-Control': 'no-store',
      },
    })
  } catch {
    return errorResponse(502, 'network', 'The server is not answering. Try again in a minute.')
  }
}
