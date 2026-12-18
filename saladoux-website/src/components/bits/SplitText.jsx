/*
 * SplitText, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/TextAnimations/SplitText
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes: splits by word (never mid-word, so lines wrap normally), staggers with GSAP once on
 * mount, and keeps the whole sentence in one accessible name. With prefers-reduced-motion the
 * text is simply there.
 */
import { gsap } from 'gsap'
import { Fragment, useLayoutEffect, useRef, useState } from 'react'
import { prefersReducedMotion } from './motion.js'

export default function SplitText({ text, as: Tag = 'h1', className = '', delay = 0.05, duration = 0.7, ...rest }) {
  const ref = useRef(null)
  const [reduce] = useState(prefersReducedMotion)
  const words = text.split(' ')

  useLayoutEffect(() => {
    if (reduce || !ref.current) return undefined
    const ctx = gsap.context(() => {
      gsap.from('.split__word', { yPercent: 70, autoAlpha: 0, rotate: 3, duration, ease: 'power3.out', stagger: delay })
    }, ref)
    return () => ctx.revert()
  }, [reduce, delay, duration])

  return (
    <Tag ref={ref} className={`split ${className}`} aria-label={text} tabIndex={-1} {...rest}>
      {words.map((w, i) => (
        <Fragment key={`${w}-${i}`}>
          <span className="split__clip" aria-hidden="true">
            <span className="split__word">{w}</span>
          </span>
          {i < words.length - 1 ? ' ' : null}
        </Fragment>
      ))}
    </Tag>
  )
}
