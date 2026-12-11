/*
 * AnimatedContent, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/Animations/AnimatedContent
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes for Fennick: only the vertical slide with an optional stagger over direct children, played once
 * when the block scrolls into view. Content is visible by default and is only hidden by the script that is
 * about to animate it, and nothing is hidden or moved when prefers-reduced-motion is set.
 */
import { gsap } from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { useLayoutEffect, useRef } from 'react'

gsap.registerPlugin(ScrollTrigger)

export default function AnimatedContent({ children, as: Tag = 'div', distance = 28, duration = 0.7, stagger = 0, threshold = 0.12, className = '', ...rest }) {
  const ref = useRef(null)

  useLayoutEffect(() => {
    const el = ref.current
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    if (!el || reduce) return undefined
    const ctx = gsap.context(() => {
      const targets = stagger > 0 && el.children.length ? Array.from(el.children) : [el]
      gsap.set(targets, { y: distance, autoAlpha: 0 })
      ScrollTrigger.create({
        trigger: el,
        start: `top ${Math.round((1 - threshold) * 100)}%`,
        once: true,
        onEnter: () => gsap.to(targets, { y: 0, autoAlpha: 1, duration, ease: 'power3.out', stagger, clearProps: 'transform,opacity,visibility' }),
      })
    }, el)
    return () => ctx.revert()
  }, [distance, duration, stagger, threshold])

  return <Tag ref={ref} className={className} {...rest}>{children}</Tag>
}
