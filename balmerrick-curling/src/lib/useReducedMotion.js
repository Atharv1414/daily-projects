import { useEffect, useState } from 'react'

const QUERY = '(prefers-reduced-motion: reduce)'

export function useReducedMotion() {
  const [reduced, setReduced] = useState(() => window.matchMedia?.(QUERY).matches ?? false)
  useEffect(() => {
    const query = window.matchMedia?.(QUERY)
    const update = () => setReduced(query.matches)
    query?.addEventListener('change', update)
    return () => query?.removeEventListener('change', update)
  }, [])
  return reduced
}
