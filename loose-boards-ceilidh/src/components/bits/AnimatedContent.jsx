/*
 * AnimatedContent, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/Animations/AnimatedContent
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes for Loose Boards: rebuilt on motion instead of GSAP, one short rise, once. Text is never
 * faded out, so it is readable before the animation and passes contrast checks during it.
 */
import { motion, useReducedMotion } from 'motion/react'

export default function AnimatedContent({ children, distance = 28, delay = 0, className }) {
  const still = useReducedMotion()
  return (
    <motion.div
      className={className}
      initial={still ? false : { y: distance }}
      whileInView={{ y: 0 }}
      viewport={{ once: true, amount: 0.1 }}
      transition={{ duration: 0.6, delay, ease: [0.22, 1, 0.36, 1] }}
    >
      {children}
    </motion.div>
  )
}
