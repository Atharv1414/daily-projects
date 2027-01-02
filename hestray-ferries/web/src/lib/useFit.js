import { useEffect, useState } from 'react'
import { api } from './api.js'

/**
 * Asks the ship whether a trip fits, a moment after the last change. The last good answer stays
 * on screen while the next one is fetched, so the deck doesn't flash empty with every key press.
 */
export function useFit(sailing, body, delay = 250) {
  const question = sailing && body ? JSON.stringify([sailing, body]) : null
  const [state, setState] = useState({ question: null, fit: null, error: null })
  useEffect(() => {
    if (!question) return undefined
    let live = true
    const [code, trip] = JSON.parse(question)
    const timer = setTimeout(() => {
      api(`/sailings/${encodeURIComponent(code)}/fit`, { method: 'POST', body: trip }).then(
        (fit) => live && setState({ question, fit, error: null }),
        (error) => live && setState({ question, fit: null, error }),
      )
    }, delay)
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [question, delay])
  return { fit: state.fit, error: state.error, asking: Boolean(question) && state.question !== question }
}
