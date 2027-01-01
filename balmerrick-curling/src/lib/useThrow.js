import { useCallback, useEffect, useRef, useState } from 'react'
import { advance, isSwept, STEP, throwStone, thrown } from '../ice/stones.js'

/** A real draw takes about 27 seconds. Five times as fast keeps the suspense and loses the wait. */
const PACE = 5
const copy = (world) => ({ stones: world.stones.map((s) => ({ ...s })), time: world.time, swept: isSwept(world), done: world.done, hits: [...world.hits] })

/** Runs a throw against the clock, or straight to the end for people who prefer less motion. */
export function useThrow({ reduced, onDone }) {
  const [view, setView] = useState(null)
  const frame = useRef(0)
  const world = useRef(null)
  const done = useRef(onDone)
  useEffect(() => { done.current = onDone })

  const stop = useCallback(() => {
    window.cancelAnimationFrame(frame.current)
    world.current = null
  }, [])
  useEffect(() => stop, [stop])

  const start = useCallback((stones, shot, ice) => {
    stop()
    const w = throwStone(stones, shot, ice)
    world.current = w
    const finish = () => {
      setView(copy(w))
      done.current?.(w)
    }
    if (reduced) {
      while (!w.done) advance(w)
      finish()
      return
    }
    setView(copy(w))
    let last = null
    let owed = 0
    const tick = (now) => {
      if (world.current !== w) return
      owed += Math.min(0.1, last === null ? 0 : (now - last) / 1000) * PACE
      last = now
      for (; owed >= STEP && !w.done; owed -= STEP) advance(w)
      if (w.done) return finish()
      setView(copy(w))
      frame.current = window.requestAnimationFrame(tick)
    }
    frame.current = window.requestAnimationFrame(tick)
  }, [reduced, stop])

  /** Sweepers start now and carry on until the stone stops. Tells the caller how many metres were left. */
  const sweepNow = useCallback(() => {
    const w = world.current
    if (!w || w.done) return null
    const { x } = thrown(w)
    w.sweepFrom = Math.min(w.sweepFrom, x)
    return -x
  }, [])

  const clear = useCallback(() => {
    stop()
    setView(null)
  }, [stop])

  return { view, running: view !== null && !view.done, start, sweepNow, clear }
}
