/*
 * BlurText, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/TextAnimations/BlurText
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes: works on any heading level and keeps the whole sentence as the accessible name, animates
 * each word once when the heading scrolls into view (motion's whileInView), and renders plain text
 * under prefers-reduced-motion so nothing waits on JavaScript to be readable.
 */
import { motion } from 'motion/react'
import { useState } from 'react'
import { prefersReducedMotion } from './motion.js'

export default function BlurText({ text, as: Tag = 'h2', className = '', delay = 0.06, ...rest }) {
  const [reduce] = useState(prefersReducedMotion)
  if (reduce) return <Tag className={className} {...rest}>{text}</Tag>
  const words = text.split(' ')
  return (
    <Tag className={`blur-text ${className}`} aria-label={text} {...rest}>
      {words.map((w, i) => (
        <motion.span
          key={`${w}-${i}`}
          aria-hidden="true"
          className="blur-text__word"
          initial={{ filter: 'blur(8px)', opacity: 0, y: -12 }}
          whileInView={{ filter: 'blur(0px)', opacity: 1, y: 0 }}
          viewport={{ once: true, margin: '0px 0px -10% 0px' }}
          transition={{ duration: 0.5, delay: i * delay, ease: 'easeOut' }}
        >
          {w}
          {i < words.length - 1 ? '\u00a0' : null}
        </motion.span>
      ))}
    </Tag>
  )
}
