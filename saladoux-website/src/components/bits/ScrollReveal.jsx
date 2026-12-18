/*
 * ScrollReveal, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/TextAnimations/ScrollReveal
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes: only the word-by-word opacity reveal (no blur or rotation), driven by GSAP ScrollTrigger
 * scrubbing as the line crosses the middle of the screen; one accessible text node; fully shown
 * under prefers-reduced-motion.
 */
import { gsap } from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { useLayoutEffect, useRef, useState } from 'react'
import { prefersReducedMotion } from './motion.js'

gsap.registerPlugin(ScrollTrigger)

export default function ScrollReveal({ text, as: Tag = 'p', className = '' }) {
  const ref = useRef(null)
  const [reduce] = useState(prefersReducedMotion)

  useLayoutEffect(() => {
    if (reduce || !ref.current) return undefined
    const ctx = gsap.context(() => {
      gsap.fromTo(
        '.scroll-reveal__word',
        { opacity: 0.2 },
        { opacity: 1, ease: 'none', stagger: 0.08, scrollTrigger: { trigger: ref.current, start: 'top 85%', end: 'bottom 45%', scrub: true } },
      )
    }, ref)
    return () => ctx.revert()
  }, [reduce])

  return (
    <Tag ref={ref} className={`scroll-reveal ${className}`}>
      <span className="sr-only">{text}</span>
      {text.split(' ').map((w, i) => (
        <span key={`${w}-${i}`} className="scroll-reveal__word" aria-hidden="true">{w} </span>
      ))}
    </Tag>
  )
}
