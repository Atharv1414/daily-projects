/*
 * ScrollVelocity, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/TextAnimations/ScrollVelocity
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes: uses motion's scroll velocity to speed up a CSS-free transform loop, one row only,
 * copies are hidden from screen readers (the list is read once), and with prefers-reduced-motion
 * the row stands still and wraps instead.
 */
import { motion, useAnimationFrame, useMotionValue, useScroll, useSpring, useTransform, useVelocity } from 'motion/react'
import { useRef, useState } from 'react'
import { prefersReducedMotion } from './motion.js'

const wrap = (min, max, v) => {
  const range = max - min
  return ((((v - min) % range) + range) % range) + min
}

function Row({ items, speed }) {
  const x = useMotionValue(0)
  const { scrollY } = useScroll()
  const velocity = useSpring(useVelocity(scrollY), { damping: 50, stiffness: 400 })
  const factor = useTransform(velocity, [0, 1000], [0, 4], { clamp: false })
  const translate = useTransform(x, (v) => `${wrap(-50, 0, v)}%`)
  const direction = useRef(-1)

  useAnimationFrame((_, delta) => {
    const f = factor.get()
    if (f < 0) direction.current = 1
    else if (f > 0) direction.current = -1
    x.set(x.get() + direction.current * speed * (delta / 1000) * (1 + Math.abs(f)))
  })

  return (
    <motion.div className="velocity__track" style={{ x: translate }}>
      {[0, 1].map((copy) => (
        <span key={copy} className="velocity__set" aria-hidden={copy === 1 ? 'true' : undefined}>
          {items.map((t) => (
            <span key={t} className="velocity__item">{t}</span>
          ))}
        </span>
      ))}
    </motion.div>
  )
}

export default function ScrollVelocity({ items, speed = 2, label }) {
  const [reduce] = useState(prefersReducedMotion)
  return (
    <div className={`velocity${reduce ? ' velocity--still' : ''}`} role="region" aria-label={label}>
      {reduce ? (
        <p className="velocity__set">{items.map((t) => <span key={t} className="velocity__item">{t}</span>)}</p>
      ) : (
        <Row items={items} speed={speed} />
      )}
    </div>
  )
}
