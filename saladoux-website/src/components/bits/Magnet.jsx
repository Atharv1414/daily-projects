/*
 * Magnet, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/Animations/Magnet
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes: wraps one link or button, pulls only while the pointer is over it (no window-wide
 * listener), uses a transform on the wrapper so the control's own focus ring stays put, and does
 * nothing for touch or under prefers-reduced-motion.
 */
import { useRef, useState } from 'react'
import { prefersReducedMotion } from './motion.js'

export default function Magnet({ children, strength = 4, className = '' }) {
  const ref = useRef(null)
  const [reduce] = useState(prefersReducedMotion)
  const move = (e) => {
    if (reduce || e.pointerType !== 'mouse' || !ref.current) return
    const r = ref.current.getBoundingClientRect()
    const dx = (e.clientX - (r.left + r.width / 2)) / strength
    const dy = (e.clientY - (r.top + r.height / 2)) / strength
    ref.current.style.transform = `translate3d(${dx}px, ${dy}px, 0)`
  }
  const leave = () => {
    if (ref.current) ref.current.style.transform = ''
  }
  return (
    <span ref={ref} className={`magnet ${className}`} onPointerMove={move} onPointerLeave={leave}>
      {children}
    </span>
  )
}
