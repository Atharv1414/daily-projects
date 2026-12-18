/*
 * ClickSpark, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/Animations/ClickSpark
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes: one shared canvas fixed over the page (sparks are not clipped by the clicked element),
 * fired only from clicks inside the wrapped area on buttons, drawn in the theme's sage, sized for
 * the device pixel ratio, and skipped entirely under prefers-reduced-motion.
 */
import { useEffect, useRef, useState } from 'react'
import { prefersReducedMotion } from './motion.js'

export default function ClickSpark({ children, colour = '#7f8a6e', count = 8, radius = 18, duration = 420 }) {
  const canvas = useRef(null)
  const sparks = useRef([])
  const frame = useRef(0)
  const [reduce] = useState(prefersReducedMotion)

  useEffect(() => {
    if (reduce) return undefined
    const c = canvas.current
    const resize = () => {
      const dpr = window.devicePixelRatio || 1
      c.width = innerWidth * dpr
      c.height = innerHeight * dpr
      c.getContext('2d')?.setTransform(dpr, 0, 0, dpr, 0, 0)
    }
    resize()
    window.addEventListener('resize', resize)
    return () => {
      window.removeEventListener('resize', resize)
      cancelAnimationFrame(frame.current)
    }
  }, [reduce])

  const draw = (now) => {
    const ctx = canvas.current?.getContext('2d')
    if (!ctx) return
    ctx.clearRect(0, 0, innerWidth, innerHeight)
    sparks.current = sparks.current.filter((s) => now - s.start < duration)
    for (const s of sparks.current) {
      const t = (now - s.start) / duration
      const eased = t * (2 - t)
      const d = eased * radius
      const len = 9 * (1 - eased)
      ctx.strokeStyle = colour
      ctx.lineWidth = 2
      ctx.lineCap = 'round'
      ctx.beginPath()
      ctx.moveTo(s.x + d * Math.cos(s.a), s.y + d * Math.sin(s.a))
      ctx.lineTo(s.x + (d + len) * Math.cos(s.a), s.y + (d + len) * Math.sin(s.a))
      ctx.stroke()
    }
    if (sparks.current.length) frame.current = requestAnimationFrame(draw)
  }

  const onClick = (e) => {
    const button = e.target.closest('button')
    if (reduce || !button) return
    // a keyboard "click" has no pointer position: spark from the middle of the button instead
    const r = button.getBoundingClientRect()
    const x = e.detail === 0 ? r.left + r.width / 2 : e.clientX
    const y = e.detail === 0 ? r.top + r.height / 2 : e.clientY
    const start = performance.now()
    for (let i = 0; i < count; i += 1) sparks.current.push({ x, y, a: (2 * Math.PI * i) / count, start })
    cancelAnimationFrame(frame.current)
    frame.current = requestAnimationFrame(draw)
  }

  return (
    <div className="click-spark" onClickCapture={onClick}>
      {reduce ? null : <canvas ref={canvas} className="click-spark__canvas" aria-hidden="true" />}
      {children}
    </div>
  )
}
