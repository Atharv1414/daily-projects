/*
 * SpotlightCard, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/Components/SpotlightCard
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes: the glow follows the pointer through two CSS custom properties instead of React state
 * (no re-render on every mouse move), it also lights up when anything inside has keyboard focus,
 * and the colour comes from the theme.
 */
import { useRef } from 'react'

export default function SpotlightCard({ as: Tag = 'article', className = '', children, ...rest }) {
  const ref = useRef(null)
  const onPointerMove = (e) => {
    const el = ref.current
    if (!el) return
    const r = el.getBoundingClientRect()
    el.style.setProperty('--spot-x', `${e.clientX - r.left}px`)
    el.style.setProperty('--spot-y', `${e.clientY - r.top}px`)
  }
  return (
    <Tag ref={ref} className={`spotlight ${className}`} onPointerMove={onPointerMove} {...rest}>
      {children}
    </Tag>
  )
}
