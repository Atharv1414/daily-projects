// Adapted from React Bits — https://github.com/DavidHDev/react-bits
// (src/content/Animations/FadeContent), MIT + Commons Clause, (c) David Haz.
// Changes: plain JavaScript and CSS instead of the motion library, and the content is
// always in the document — the fade is only a class, so reduced motion and search
// engines both see finished text.

import { useEffect, useRef, useState } from 'react'

export default function FadeContent({ children, threshold = 0.15, as: Tag = 'div', ...rest }) {
  const node = useRef(null)
  const [shown, setShown] = useState(false)

  useEffect(() => {
    const element = node.current
    if (!element || typeof IntersectionObserver !== 'function') {
      setShown(true)
      return undefined
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setShown(true)
          observer.disconnect()
        }
      },
      { threshold },
    )
    observer.observe(element)
    return () => observer.disconnect()
  }, [threshold])

  return (
    <Tag ref={node} className={`fade-in${shown ? ' is-in' : ''}`} {...rest}>
      {children}
    </Tag>
  )
}
