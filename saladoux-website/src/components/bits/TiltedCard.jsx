/*
 * TiltedCard, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/Components/TiltedCard
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes: wraps any children instead of an image, tilts with motion springs only for a mouse
 * (never for touch), a gentler maximum angle, no caption tooltip, and no movement at all under
 * prefers-reduced-motion.
 */
import { motion, useMotionValue, useSpring } from 'motion/react'
import { useRef, useState } from 'react'
import { prefersReducedMotion } from './motion.js'

const SPRING = { damping: 30, stiffness: 100, mass: 2 }

export default function TiltedCard({ children, className = '', maxTilt = 8, scaleOnHover = 1.03 }) {
  const ref = useRef(null)
  const [reduce] = useState(prefersReducedMotion)
  const rotateX = useSpring(useMotionValue(0), SPRING)
  const rotateY = useSpring(useMotionValue(0), SPRING)
  const scale = useSpring(1, SPRING)

  const move = (e) => {
    if (reduce || e.pointerType !== 'mouse' || !ref.current) return
    const r = ref.current.getBoundingClientRect()
    const x = (e.clientX - r.left) / r.width - 0.5
    const y = (e.clientY - r.top) / r.height - 0.5
    rotateX.set(-y * 2 * maxTilt)
    rotateY.set(x * 2 * maxTilt)
  }
  const enter = (e) => {
    if (!reduce && e.pointerType === 'mouse') scale.set(scaleOnHover)
  }
  const leave = () => {
    rotateX.set(0)
    rotateY.set(0)
    scale.set(1)
  }

  return (
    <div ref={ref} className={`tilted ${className}`} onPointerMove={move} onPointerEnter={enter} onPointerLeave={leave}>
      <motion.div className="tilted__inner" style={reduce ? undefined : { rotateX, rotateY, scale }}>
        {children}
      </motion.div>
    </div>
  )
}
