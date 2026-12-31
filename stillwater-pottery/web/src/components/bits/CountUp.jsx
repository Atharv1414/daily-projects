// Adapted from React Bits — https://github.com/DavidHDev/react-bits
// (src/content/TextAnimations/CountUp), MIT + Commons Clause, (c) David Haz.
// Changes: plain JavaScript, no motion dependency, respects prefers-reduced-motion,
// and renders the final value immediately for anybody who has asked for less motion
// or has JavaScript timers throttled.

import { useEffect, useRef, useState } from 'react'

const prefersReducedMotion = () =>
  typeof window !== 'undefined' &&
  typeof window.matchMedia === 'function' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

export default function CountUp({ to, from = 0, duration = 900, decimals = 0, suffix = '' }) {
  const [value, setValue] = useState(prefersReducedMotion() ? to : from)
  const frame = useRef(0)

  useEffect(() => {
    if (prefersReducedMotion()) {
      setValue(to)
      return undefined
    }
    const start = performance.now()
    const tick = (now) => {
      const share = Math.min(1, (now - start) / duration)
      const eased = 1 - (1 - share) ** 3
      setValue(from + (to - from) * eased)
      if (share < 1) frame.current = requestAnimationFrame(tick)
    }
    frame.current = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame.current)
  }, [to, from, duration])

  return <>{value.toFixed(decimals)}{suffix}</>
}
