import { useCallback, useEffect, useRef, useState } from 'react'

const reduced = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

/** A jig at 114 beats a minute has a bar every 1.05 seconds. */
export const BAR_SECONDS = 1.05

/**
 * Where we are in the music. The exact position lives in a ref and goes to `onFrame` sixty times a
 * second without React rendering anything. React only hears about it when the bar changes.
 *
 * With reduced motion the dance moves on one bar at a time instead of gliding.
 */
export function useClock(bars, onFrame, { autoplay = false } = {}) {
  const position = useRef(0)
  const frame = useRef(onFrame)
  const [bar, setBar] = useState(0)
  const [playing, setPlaying] = useState(() => autoplay && !reduced())
  const [speed, setSpeed] = useState(1)

  useEffect(() => {
    frame.current = onFrame
    onFrame(position.current)
  }, [onFrame])

  const seek = useCallback(
    (to) => {
      position.current = ((to % bars) + bars) % bars
      frame.current(position.current)
      setBar(Math.floor(position.current))
    },
    [bars],
  )

  useEffect(() => {
    if (!playing) return undefined
    const steps = reduced()
    let last = performance.now()
    let handle = 0
    let exact = position.current
    const tick = (now) => {
      // A tab that was in the background should carry on, not leap ahead.
      exact = (exact + (Math.min(100, now - last) / 1000 / BAR_SECONDS) * speed) % bars
      last = now
      const shown = steps ? Math.floor(exact) : exact
      if (shown !== position.current) {
        position.current = shown
        frame.current(shown)
        setBar(Math.floor(shown))
      }
      handle = requestAnimationFrame(tick)
    }
    handle = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(handle)
  }, [playing, speed, bars])

  return { bar, playing, setPlaying, speed, setSpeed, seek }
}
