import { useCallback, useEffect, useRef, useState } from 'react'
import { newBox, tick, work } from '../box/trains.js'

const LONGEST_STEP = 0.1 // a tab left in the background must not jump a train through a signal

/**
 * Holds the box and keeps it moving. `beforeTick` lets a page add trains as time passes.
 * Time stands still while nothing is moving, unless `alwaysRunning` is set.
 */
export function useBox({ start, running = true, alwaysRunning = false, beforeTick } = {}) {
  const [box, setBox] = useState(() => newBox(start))
  const [answer, setAnswer] = useState(null)
  const latest = useRef(box)
  const hook = useRef(beforeTick)

  useEffect(() => {
    hook.current = beforeTick
  })

  const change = useCallback((next) => {
    latest.current = typeof next === 'function' ? next(latest.current) : next
    setBox(latest.current)
  }, [])

  const moving = running && (alwaysRunning || box.trains.length > 0 || box.queue.length > 0)
  useEffect(() => {
    if (!moving) return undefined
    let frame
    let before
    const step = (now) => {
      const dt = before === undefined ? 0 : Math.min((now - before) / 1000, LONGEST_STEP)
      before = now
      change((b) => tick(hook.current ? hook.current(b) : b, dt))
      frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [moving, change])

  const pull = useCallback((n) => {
    const result = work(latest.current, n)
    change(result.box)
    setAnswer((last) => ({ n, moved: result.moved, held: result.held, by: result.by, count: (last?.count ?? 0) + 1 }))
    return result
  }, [change])

  const reset = useCallback((next = newBox()) => {
    change(next)
    setAnswer(null)
  }, [change])

  return { box, answer, pull, change, reset }
}
