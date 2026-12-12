/** Thin fetch wrapper. Every failure becomes an ApiError with a message people can act on. */
export class ApiError extends Error {
  constructor(message, status = 0, code = 'network') {
    super(message)
    this.status = status
    this.code = code
  }
}

const TOKEN_KEY = 'steepside.rider'

export function riderSession() {
  try {
    return JSON.parse(sessionStorage.getItem(TOKEN_KEY) || 'null')
  } catch {
    return null
  }
}

export function saveRiderSession(session) {
  if (session) sessionStorage.setItem(TOKEN_KEY, JSON.stringify(session))
  else sessionStorage.removeItem(TOKEN_KEY)
}

export async function api(path, { method = 'GET', body, headers = {}, auth = false } = {}) {
  const finalHeaders = { Accept: 'application/json', ...headers }
  if (body !== undefined) finalHeaders['Content-Type'] = 'application/json'
  if (auth) {
    const session = riderSession()
    if (session?.token) finalHeaders.Authorization = `Bearer ${session.token}`
  }
  let response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: finalHeaders,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError('We could not reach the co-op’s booking service. Check your connection and try again.')
  }
  let data
  try {
    data = await response.json()
  } catch {
    data = null
  }
  if (!response.ok) {
    const message =
      data?.message ??
      (Array.isArray(data?.detail) ? 'Some details are missing or not valid.' : `Something went wrong (${response.status}).`)
    throw new ApiError(message, response.status, data?.error ?? 'http')
  }
  return data
}

/** One key per distinct booking attempt, so a double tap or a retry never books twice. */
export function idempotencyKey() {
  const bytes = new Uint8Array(12)
  crypto.getRandomValues(bytes)
  return `web-${[...bytes].map((b) => b.toString(16).padStart(2, '0')).join('')}`
}
