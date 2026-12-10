/**
 * The only module that knows about HTTP. The responses it expects are recorded in
 * contract/examples.json, which the unit tests and browser tests replay.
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

export async function request(path, { method = 'GET', body, card, key, signal } = {}) {
  const headers = { accept: 'application/json' }
  if (body !== undefined) headers['content-type'] = 'application/json'
  if (card) headers.authorization = `Bearer ${card}`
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
    throw new ApiError(0, 'We could not reach the library. Check your connection and try again.', 'offline')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const problem = data?.error
    throw new ApiError(
      response.status,
      problem?.message ?? 'The library system is not answering. Please try again in a minute.',
      problem?.code,
      problem?.details,
    )
  }
  return data
}

/** Loads a GET resource and loads it again when the path or card changes. */
export function useResource(path, card) {
  const [state, setState] = useState({ status: 'loading', data: null, error: null })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (!path) return undefined
    const controller = new AbortController()
    setState((s) => ({ ...s, status: s.data ? 'refreshing' : 'loading' }))
    request(path, { card, signal: controller.signal })
      .then((data) => setState({ status: 'ready', data, error: null }))
      .catch((error) => {
        if (error.name !== 'AbortError') setState({ status: 'error', data: null, error })
      })
    return () => controller.abort()
  }, [path, card, attempt])
  const reload = useCallback(() => setAttempt((n) => n + 1), [])
  return { ...state, reload }
}
