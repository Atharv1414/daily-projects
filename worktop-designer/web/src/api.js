/**
 * The only module that knows about HTTP. Paths match the keys in contract/contract.json,
 * which the unit tests and browser tests replay.
 */
import { useCallback, useEffect, useState } from 'react'

const BASE = '/api'

export class ApiError extends Error {
  constructor(status, message, code = 'error', details = []) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

export const paths = {
  quote: (ref) => `/quotes/${encodeURIComponent(ref)}`,
  quotes: () => '/quotes',
  booking: (ref) => `/quotes/${encodeURIComponent(ref)}/booking`,
  weeks: (hoursTenths) => (hoursTenths ? `/workshop/weeks?count=12&hours_tenths=${hoursTenths}` : '/workshop/weeks?count=12'),
}

export async function request(path, { method = 'GET', body, headers = {}, signal } = {}) {
  const all = { accept: 'application/json', ...headers }
  if (body !== undefined) all['content-type'] = 'application/json'
  let response
  try {
    response = await fetch(BASE + path, { method, headers: all, signal, body: body === undefined ? undefined : JSON.stringify(body) })
  } catch (err) {
    if (err.name === 'AbortError') throw err
    throw new ApiError(0, 'We could not reach the workshop system. Your drawing is safe in the address bar; please try again.', 'offline')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(
      response.status,
      data?.error?.message ?? `The workshop system answered ${response.status}`,
      data?.error?.code ?? 'error',
      data?.error?.details ?? [],
    )
  }
  return data
}

export function useResource(path) {
  const [state, setState] = useState({ status: 'loading', data: null, error: null })
  const [nonce, setNonce] = useState(0)
  useEffect(() => {
    if (!path) return undefined
    const controller = new AbortController()
    setState((s) => ({ ...s, status: 'loading' }))
    request(path, { signal: controller.signal })
      .then((data) => setState({ status: 'ready', data, error: null }))
      .catch((error) => {
        if (error.name !== 'AbortError') setState({ status: 'error', data: null, error })
      })
    return () => controller.abort()
  }, [path, nonce])
  const reload = useCallback(() => setNonce((n) => n + 1), [])
  return { ...state, reload }
}

export function newIdempotencyKey() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  return `k-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`
}
