/*
 * FadeContent, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/Animations/FadeContent
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes for Saltmarsh Press: a short rise and fade, once, when a section scrolls into view.
 * The content is always in the page (so tests, search and screen readers see it); only its
 * opacity moves. With prefers-reduced-motion, or before the observer exists, it simply shows.
 */
import { useEffect, useRef, useState } from 'react'

export default function FadeContent({ children, as: Tag = 'div', delay = 0, className = '', ...rest }) {
  const ref = useRef(null)
  const [shown, setShown] = useState(true)

  useEffect(() => {
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches !== false
    if (reduce || typeof IntersectionObserver === 'undefined' || !ref.current) return undefined
    const box = ref.current.getBoundingClientRect()
    if (box.top < window.innerHeight) return undefined // already on screen: don't flash it
    setShown(false)
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setShown(true)
          observer.disconnect()
        }
      },
      { threshold: 0.12 },
    )
    observer.observe(ref.current)
    return () => observer.disconnect()
  }, [])

  return (
    <Tag
      ref={ref}
      className={`fade-content ${shown ? 'is-shown' : ''} ${className}`.trim()}
      style={{ transitionDelay: `${delay}ms` }}
      {...rest}
    >
      {children}
    </Tag>
  )
}
