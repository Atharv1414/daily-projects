/*
 * CountUp, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/TextAnimations/CountUp
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes for Quoin Street: trimmed to the plain "count" mode (no rolling odometer), uses motion's animate()
 * with the original ease-out curve, counts from the previous value when the target changes (so a new
 * litre figure glides rather than restarting from zero), formats with Intl for en-GB, and shows the
 * final value at once when prefers-reduced-motion is set. Screen readers get the final value only.
 */
import { animate, useInView } from 'motion/react'
import { useEffect, useRef, useState } from 'react'

const reduced = () => (typeof window === 'undefined' ? true : (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false))

export default function CountUp({ to, decimals = 0, duration = 0.9, prefix = '', suffix = '', className = '' }) {
  const ref = useRef(null)
  const inView = useInView(ref, { once: true, margin: '0px' })
  const [shown, setShown] = useState(() => (reduced() ? to : 0))
  const last = useRef(reduced() ? to : 0)
  const format = (v) => new Intl.NumberFormat('en-GB', { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(v)

  useEffect(() => {
    if (reduced()) {
      last.current = to
      setShown(to)
      return undefined
    }
    if (!inView) return undefined
    const controls = animate(last.current, to, {
      duration,
      ease: [0.33, 1, 0.68, 1],
      onUpdate: (v) => setShown(v),
      onComplete: () => { last.current = to },
    })
    return () => {
      controls.stop()
      last.current = to
    }
  }, [to, inView, duration])

  return (
    <span ref={ref} className={className}>
      <span aria-hidden="true">{prefix}{format(shown)}{suffix}</span>
      <span className="visually-hidden">{prefix}{format(to)}{suffix}</span>
    </span>
  )
}
