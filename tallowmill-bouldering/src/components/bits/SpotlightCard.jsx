/*
 * SpotlightCard, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/Components/SpotlightCard
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes for Tallowmill: trimmed to the circular spotlight, coloured from the site's tokens
 * (--spot), follows keyboard focus as well as the pointer, and with prefers-reduced-motion the
 * light jumps straight to the pointer instead of easing after it.
 */
import { useEffect, useRef } from 'react'
import './SpotlightCard.scss'

export default function SpotlightCard({ as: Tag = 'div', className = '', size = 260, children, ...rest }) {
  const root = useRef(null)
  const light = useRef(null)

  useEffect(() => {
    const el = root.current
    const glow = light.current
    if (!el || !glow) return undefined
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    const state = { x: 0, y: 0, tx: 0, ty: 0, on: 0, target: 0 }
    let raf = 0

    const paint = () => {
      glow.style.background = `radial-gradient(circle ${size}px at ${state.x.toFixed(1)}px ${state.y.toFixed(1)}px, var(--spot) 0%, transparent 70%)`
      glow.style.opacity = String(state.on)
    }
    const tick = () => {
      raf = 0
      const follow = reduce ? 1 : 0.2
      state.x += (state.tx - state.x) * follow
      state.y += (state.ty - state.y) * follow
      state.on += (state.target - state.on) * (reduce ? 1 : 0.15)
      paint()
      if (Math.abs(state.tx - state.x) + Math.abs(state.ty - state.y) > 0.3 || Math.abs(state.target - state.on) > 0.01) raf = requestAnimationFrame(tick)
    }
    const wake = () => {
      if (!raf) raf = requestAnimationFrame(tick)
    }
    const aim = (x, y) => {
      const r = el.getBoundingClientRect()
      state.tx = x - r.left
      state.ty = y - r.top
      if (state.on < 0.02) {
        state.x = state.tx
        state.y = state.ty
      }
    }
    const onMove = (e) => {
      aim(e.clientX, e.clientY)
      state.target = 1
      wake()
    }
    const onLeave = () => {
      state.target = 0
      wake()
    }
    const onFocus = (e) => {
      if (!(e.target instanceof Element) || !e.target.matches(':focus-visible')) return
      const b = e.target.getBoundingClientRect()
      aim(b.left + b.width / 2, b.top + b.height / 2)
      state.target = 1
      wake()
    }
    el.addEventListener('pointermove', onMove)
    el.addEventListener('pointerleave', onLeave)
    el.addEventListener('focusin', onFocus)
    el.addEventListener('focusout', onLeave)
    return () => {
      cancelAnimationFrame(raf)
      el.removeEventListener('pointermove', onMove)
      el.removeEventListener('pointerleave', onLeave)
      el.removeEventListener('focusin', onFocus)
      el.removeEventListener('focusout', onLeave)
    }
  }, [size])

  return (
    <Tag ref={root} className={`spotlight-card ${className}`.trim()} {...rest}>
      <span ref={light} className="spotlight-card__light" aria-hidden="true" />
      {children}
    </Tag>
  )
}
