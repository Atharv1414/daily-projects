import { useEffect, useState } from 'react'
import { londonNow } from '../visit/calendar.js'

/** The time in the garden, checked each minute, so a page left open overnight moves on to the new day. */
export function useNow() {
  const [now, setNow] = useState(() => londonNow())
  useEffect(() => {
    const timer = setInterval(() => setNow(londonNow()), 60_000)
    return () => clearInterval(timer)
  }, [])
  return now
}
