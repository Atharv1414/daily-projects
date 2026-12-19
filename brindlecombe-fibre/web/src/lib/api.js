/** Thin fetch wrapper. Every failure becomes an ApiError with a message people can act on. */
import { useEffect, useState } from 'react'

export class ApiError extends Error {
  constructor(message, status = 0, code = 'network') {
    super(message)
    this.status = status
    this.code = code
  }
}

export async function api(path, { method = 'GET', body, headers = {} } = {}) {
  const finalHeaders = { Accept: 'application/json', ...headers }
  if (body !== undefined) finalHeaders['Content-Type'] = 'application/json'
  let response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: finalHeaders,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError('We could not reach the pledge service. Check your connection and try again.')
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

/** Loads a GET endpoint. Returns { data, error, loading }; a null path loads nothing. */
export function useApi(path) {
  const [state, setState] = useState({ data: null, error: null, loading: Boolean(path), path })
  if (state.path !== path) setState({ data: null, error: null, loading: Boolean(path), path })
  useEffect(() => {
    if (!path) return undefined
    let live = true
    api(path).then(
      (data) => live && setState({ data, error: null, loading: false, path }),
      (error) => live && setState({ data: null, error, loading: false, path }),
    )
    return () => {
      live = false
    }
  }, [path])
  return state
}

/** One key per pledge attempt, so a double tap or a retry never pledges twice. */
export function idempotencyKey() {
  const bytes = new Uint8Array(12)
  crypto.getRandomValues(bytes)
  return `web-${[...bytes].map((b) => b.toString(16).padStart(2, '0')).join('')}`
}
