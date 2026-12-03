/**
 * The only module that knows about HTTP. Paths match the keys in contract/examples.json,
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
  shelf: () => '/shelf',
  stats: () => '/stats',
  catalogue: () => '/catalogue',
  awaiting: () => '/vouchers/awaiting',
  stock: ({ category, expiringWithin, page = 1, pageSize = 25 }) => {
    const params = new URLSearchParams()
    if (category) params.set('category', category)
    if (expiringWithin !== undefined && expiringWithin !== null) params.set('expiring_within_days', expiringWithin)
    params.set('page', page)
    params.set('page_size', pageSize)
    return `/stock?${params}`
  },
  whoami: () => '/whoami',
  plan: () => '/parcels/plan',
  parcels: () => '/parcels',
  collect: (id) => `/parcels/${id}/collect`,
  donations: () => '/donations',
}

export async function request(path, { method = 'GET', body, token, headers = {}, signal } = {}) {
  const all = { accept: 'application/json', ...headers }
  if (body !== undefined) all['content-type'] = 'application/json'
  if (token) all.authorization = `Bearer ${token}`
  let response
  try {
    response = await fetch(BASE + path, {
      method,
      headers: all,
      signal,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (err) {
    if (err.name === 'AbortError') throw err
    throw new ApiError(0, 'We could not reach the food bank system. Please try again in a moment.', 'offline')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(
      response.status,
      data?.error?.message ?? `The food bank system answered ${response.status}`,
      data?.error?.code ?? 'error',
      data?.error?.details ?? [],
    )
  }
  return data
}

/** Loads a GET resource, re-fetching when the path or token changes. */
export function useResource(path, token) {
  const [state, setState] = useState({ status: 'loading', data: null, error: null })
  const [nonce, setNonce] = useState(0)
  useEffect(() => {
    if (!path) return undefined
    const controller = new AbortController()
    setState((s) => ({ ...s, status: 'loading' }))
    request(path, { token, signal: controller.signal })
      .then((data) => setState({ status: 'ready', data, error: null }))
      .catch((error) => {
        if (error.name !== 'AbortError') setState({ status: 'error', data: null, error })
      })
    return () => controller.abort()
  }, [path, token, nonce])
  const reload = useCallback(() => setNonce((n) => n + 1), [])
  return { ...state, reload }
}
