/**
 * The only module that knows about HTTP. The responses it expects are recorded from the real
 * API in contract/examples.json, which the unit tests and browser tests replay.
 */
import { useCallback, useEffect, useState } from 'react'

export class ApiError extends Error {
  constructor(status, message, code = 'error', details = []) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

export async function request(path, { method = 'GET', body, token, key, signal } = {}) {
  const headers = { accept: 'application/json' }
  if (body !== undefined) headers['content-type'] = 'application/json'
  if (token) headers.authorization = `Bearer ${token}`
  if (key) headers['idempotency-key'] = key
  let response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      signal,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError(0, 'We could not reach the press. Check your connection and try again.', 'offline')
  }
  if (response.status === 204) return null
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const problem = data?.error
    throw new ApiError(
      response.status,
      problem?.message ?? 'Our system is not answering. Please try again in a minute.',
      problem?.code,
      problem?.details,
    )
  }
  return data
}

/** Loads a GET resource, again when the path or token changes, and on reload(). */
export function useResource(path, token) {
  const [state, setState] = useState({ status: 'loading', data: null, error: null })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (!path) return undefined
    const controller = new AbortController()
    setState((s) => ({ ...s, status: s.data ? 'refreshing' : 'loading' }))
    request(path, { token, signal: controller.signal })
      .then((data) => setState({ status: 'ready', data, error: null }))
      .catch((error) => {
        if (error.name !== 'AbortError') setState({ status: 'error', data: null, error })
      })
    return () => controller.abort()
  }, [path, token, attempt])
  const reload = useCallback(() => setAttempt((n) => n + 1), [])
  return { ...state, reload }
}

/** Field-level messages from an ApiError, keyed by field name. */
export function fieldErrors(error) {
  const out = {}
  for (const d of error?.details ?? []) if (d.field && !out[d.field]) out[d.field] = d.message
  return out
}
