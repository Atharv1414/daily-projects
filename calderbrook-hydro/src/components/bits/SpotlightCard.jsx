/*
 * SpotlightCard, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/Components/SpotlightCard
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes for Calderbrook: the spotlight colour comes from the design tokens (a soft gorse glow in both
 * themes), it follows keyboard focus as well as the pointer (it centres on the card when focused), the
 * element type is configurable so a grant can be an <article>, and nothing moves under prefers-reduced-motion
 * (the glow simply stays centred).
 */
import { useRef } from 'react'

export default function SpotlightCard({ as: Tag = 'div', className = '', children, ...rest }) {
  const ref = useRef(null)

  const place = (x, y) => {
    const el = ref.current
    if (!el) return
    el.style.setProperty('--spot-x', `${x}px`)
    el.style.setProperty('--spot-y', `${y}px`)
  }

  const onPointerMove = (e) => {
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
    const rect = ref.current.getBoundingClientRect()
    place(e.clientX - rect.left, e.clientY - rect.top)
  }

  const onFocus = () => {
    const rect = ref.current.getBoundingClientRect()
    place(rect.width / 2, rect.height / 2)
  }

  return (
    <Tag ref={ref} className={`spotlight ${className}`} onPointerMove={onPointerMove} onFocus={onFocus} {...rest}>
      {children}
    </Tag>
  )
}
