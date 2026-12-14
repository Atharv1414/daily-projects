/*
 * FadeContent, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/Animations/FadeContent
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes for Ferncliffe: no blur (it smears small text), an IntersectionObserver plus a CSS transition
 * instead of a JS animation loop, content that is visible by default and only hidden by the script that is
 * about to fade it in, and nothing hidden at all under prefers-reduced-motion or without IntersectionObserver.
 */
import { useLayoutEffect, useRef, useState } from 'react'

export default function FadeContent({ children, as: Tag = 'div', delay = 0, threshold = 0.15, className = '', ...rest }) {
  const ref = useRef(null)
  const [state, setState] = useState('static')

  useLayoutEffect(() => {
    const el = ref.current
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? true
    if (!el || reduce || typeof IntersectionObserver === 'undefined') return undefined
    const rect = el.getBoundingClientRect()
    if (rect.top < window.innerHeight * (1 - threshold)) return undefined
    setState('hidden')
    const io = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setState('shown')
        io.disconnect()
      }
    }, { threshold })
    io.observe(el)
    return () => io.disconnect()
  }, [threshold])

  return (
    <Tag ref={ref} className={`fade fade--${state} ${className}`.trim()} style={state === 'static' ? undefined : { transitionDelay: `${delay}ms` }} {...rest}>
      {children}
    </Tag>
  )
}
