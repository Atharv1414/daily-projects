import { useCallback, useEffect, useState } from 'react'
import { londonWeekMinute } from './time.js'

/** The station clock (UK time), refreshed every 30 seconds. */
export function useStationClock() {
  const [minute, setMinute] = useState(() => londonWeekMinute())
  useEffect(() => {
    const id = setInterval(() => setMinute(londonWeekMinute()), 30_000)
    return () => clearInterval(id)
  }, [])
  return minute
}

const KEY = 'wharrowdale-radio:my-week'

function read() {
  try {
    const value = JSON.parse(window.localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(value) ? value.filter((s) => typeof s === 'string') : []
  } catch {
    return []
  }
}

/** Shows the listener has saved, kept in this browser only. */
export function useMyWeek() {
  const [slugs, setSlugs] = useState(read)

  useEffect(() => {
    const onStorage = (event) => event.key === KEY && setSlugs(read())
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  const toggle = useCallback((slug) => {
    setSlugs((previous) => {
      const next = previous.includes(slug) ? previous.filter((s) => s !== slug) : [...previous, slug]
      try {
        window.localStorage.setItem(KEY, JSON.stringify(next))
      } catch {
        // Private mode or storage full: keep it for this visit only.
      }
      return next
    })
  }, [])

  return { slugs, has: (slug) => slugs.includes(slug), toggle }
}

export function usePrefersReducedMotion() {
  const query = '(prefers-reduced-motion: reduce)'
  const [reduced, setReduced] = useState(() => window.matchMedia?.(query).matches ?? false)
  useEffect(() => {
    const list = window.matchMedia?.(query)
    if (!list) return undefined
    const onChange = () => setReduced(list.matches)
    list.addEventListener('change', onChange)
    return () => list.removeEventListener('change', onChange)
  }, [])
  return reduced
}
