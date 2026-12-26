/** Talks to the API if there is one, and to the in-browser demo if there isn't. */
import { createDemo } from './demo.js'
import { ApiError } from './errors.js'

async function call(path, { method = 'GET', body, headers = {} } = {}) {
  let response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: { ...(body && { 'content-type': 'application/json' }), ...headers },
      body: body && JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, { code: 'offline', message: "We can't reach the clinic's diary. Check your connection and try again." })
  }
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new ApiError(response.status, data.error)
  return data
}

const withCode = (code) => ({ 'X-Visit-Code': code })
const remote = {
  availability: ({ service, from, days, staffId }) => {
    const query = new URLSearchParams({ service, from, days })
    if (staffId) query.set('staff_id', staffId)
    return call(`/availability?${query}`)
  },
  hold: (body, key) => call('/visits', { method: 'POST', body, headers: { 'Idempotency-Key': key } }),
  confirm: (ref, code, body) => call(`/visits/${ref}/details`, { method: 'PUT', body, headers: withCode(code) }),
  get: (ref, code) => call(`/visits/${ref}`, { headers: withCode(code) }),
  move: (ref, code, body) => call(`/visits/${ref}/time`, { method: 'PUT', body, headers: withCode(code) }),
  cancel: (ref, code) => call(`/visits/${ref}`, { method: 'DELETE', headers: withCode(code) }),
}

let backend
/** Asked once. A static host answers /api/health with a page or a 404, not with our JSON. */
function pick() {
  backend ??= fetch('/api/health')
    .then((r) => (r.ok ? r.json() : null))
    .then((body) => (body?.status === 'ok' ? remote : createDemo()))
    .catch(() => createDemo())
  return backend
}

export const api = Object.fromEntries(
  Object.keys(remote).map((name) => [name, async (...args) => (await pick())[name](...args)]),
)

/** Remembers the private code for visits made in this browser, so it need not be typed again. */
export const codes = {
  get: (ref) => {
    try {
      return sessionStorage.getItem(`visit-${ref}`)
    } catch {
      return null
    }
  },
  set: (ref, code) => {
    try {
      sessionStorage.setItem(`visit-${ref}`, code)
    } catch {
      // Private browsing: the page still shows the code.
    }
  },
}
