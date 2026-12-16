import { useEffect, useRef } from 'react'
import { drawFromAbove, drawFront } from '../lib/draw.js'

/** Paints the yoke at the size it is shown, sharp on any screen. */
export default function YokeCanvas({ design, plan, view = 'above', label }) {
  const ref = useRef(null)

  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas.getContext?.('2d')
    if (!ctx) return undefined
    let frame = 0
    const paint = () => {
      const side = canvas.clientWidth
      if (!side) return
      // Never below double size: the stitches near the neck are only a pixel or two wide.
      const density = Math.min(3, Math.max(2, window.devicePixelRatio || 1))
      canvas.width = side * density
      canvas.height = side * density
      ctx.setTransform(density, 0, 0, density, 0, 0)
      ctx.clearRect(0, 0, side, side)
      if (view === 'front') drawFront(ctx, plan, design, side, side)
      else drawFromAbove(ctx, plan, side)
    }
    const schedule = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(paint)
    }
    schedule()
    const watch = new ResizeObserver(schedule)
    watch.observe(canvas)
    return () => {
      cancelAnimationFrame(frame)
      watch.disconnect()
    }
  }, [design, plan, view])

  return <canvas ref={ref} className="yoke-canvas" role="img" aria-label={label} />
}
