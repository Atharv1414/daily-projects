/** Talks to the API. Errors arrive as ApiError with the server's own words in them. */
import { useCallback, useEffect, useState } from 'react'

export class ApiError extends Error {
  constructor(status, { code = 'unknown', message, details = [] } = {}) {
    super(message ?? 'Something went wrong at our end. Please try again.')
    this.status = status
    this.code = code
    this.details = details
  }
}

export async function call(path, { method = 'GET', body, headers = {} } = {}) {
  let response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: { ...(body ? { 'content-type': 'application/json' } : {}), ...headers },
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(0, { code: 'offline', message: "We can't reach the workshop. Check your connection and try again." })
  }
  if (response.status === 204) return null
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new ApiError(response.status, data.error)
  return data
}

/** Loads `path`, keeping the last answer on screen while the next one is on its way. */
export function useApi(path, headers) {
  const [state, setState] = useState({ data: null, error: null, path: null })
  const [turn, setTurn] = useState(0)
  const auth = headers?.authorization

  useEffect(() => {
    if (!path) return undefined
    let current = true
    call(path, { headers: auth ? { authorization: auth } : {} })
      .then((data) => current && setState({ data, error: null, path }))
      .catch((error) => current && setState({ data: null, error, path }))
    return () => {
      current = false
    }
  }, [path, auth, turn])

  const reload = useCallback(() => setTurn((n) => n + 1), [])
  return { ...state, loading: Boolean(path) && state.path !== path, reload }
}
