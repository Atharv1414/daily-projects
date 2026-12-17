/*
 * CountUp, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/TextAnimations/CountUp
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes for Saltmarsh Press: only the plain count, once, when it scrolls into view. The real number is
 * what React renders, so it is there for screen readers, for tests and before any animation. With
 * prefers-reduced-motion nothing moves.
 */
import { animate, useInView } from 'motion/react'
import { useEffect, useRef } from 'react'

export default function CountUp({ to, duration = 1.2, className = '' }) {
  const ref = useRef(null)
  const text = useRef(null)
  const inView = useInView(ref, { once: true })

  useEffect(() => {
    if (!inView || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches !== false) return undefined
    const controls = animate(0, to, {
      duration,
      ease: [0.33, 1, 0.68, 1],
      onUpdate: (value) => {
        if (text.current) text.current.textContent = Math.round(value).toLocaleString('en-GB')
      },
    })
    return () => {
      controls.stop()
    }
  }, [inView, to, duration])

  return (
    <span ref={ref} className={className} style={{ fontVariantNumeric: 'tabular-nums' }}>
      <span ref={text} aria-hidden="true">
        {to.toLocaleString('en-GB')}
      </span>
      <span className="visually-hidden">{to.toLocaleString('en-GB')}</span>
    </span>
  )
}
