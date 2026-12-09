/*
 * FadeContent, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/Animations/FadeContent
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes for Tallowmill: only the plain fade with a small rise and optional blur, revealed once
 * when it scrolls into view. With prefers-reduced-motion it is simply visible, with no animation
 * and no hidden first frame, so nothing depends on JavaScript running to be readable.
 */
import { gsap } from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { useLayoutEffect, useRef, useState } from 'react'

gsap.registerPlugin(ScrollTrigger)

const prefersReduced = () => (typeof window === 'undefined' ? true : (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false))

export default function FadeContent({ children, as: Tag = 'div', duration = 0.7, delay = 0, blur = 4, rise = 14, threshold = 0.15, className = '', ...rest }) {
  const ref = useRef(null)
  const [reduce] = useState(prefersReduced)

  useLayoutEffect(() => {
    const el = ref.current
    if (!el || reduce) return undefined
    const ctx = gsap.context(() => {
      gsap.set(el, { autoAlpha: 0, y: rise, filter: `blur(${blur}px)` })
      ScrollTrigger.create({
        trigger: el,
        start: `top ${Math.round((1 - threshold) * 100)}%`,
        once: true,
        onEnter: () => gsap.to(el, { autoAlpha: 1, y: 0, filter: 'blur(0px)', duration, delay, ease: 'power2.out', clearProps: 'filter,transform' }),
      })
    }, el)
    return () => ctx.revert()
  }, [reduce, duration, delay, blur, rise, threshold])

  return (
    <Tag ref={ref} className={className} {...rest}>
      {children}
    </Tag>
  )
}
