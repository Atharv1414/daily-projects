/*
 * CountUp, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/TextAnimations/CountUp
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes for Loose Boards: it counts from the last value to the new one, so the evening planner's
 * figures roll when a slider moves. React always renders the real number, and with
 * prefers-reduced-motion nothing rolls.
 */
import { animate } from 'motion/react'
import { useEffect, useRef } from 'react'

export default function CountUp({ to, duration = 0.5 }) {
  const text = useRef(null)
  const shown = useRef(to)

  useEffect(() => {
    const from = shown.current
    shown.current = to
    if (from === to || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches !== false) return undefined
    const controls = animate(from, to, {
      duration,
      ease: [0.33, 1, 0.68, 1],
      onUpdate: (value) => {
        if (text.current) text.current.textContent = Math.round(value).toLocaleString('en-GB')
      },
    })
    return () => controls.stop()
  }, [to, duration])

  return (
    <>
      <span ref={text} aria-hidden="true" style={{ fontVariantNumeric: 'tabular-nums' }}>
        {to.toLocaleString('en-GB')}
      </span>
      <span className="visually-hidden">{to.toLocaleString('en-GB')}</span>
    </>
  )
}
