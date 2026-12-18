/*
 * CircularText, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/TextAnimations/CircularText
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes: letters are laid out on an SVG <textPath> (one text node, so it reads as a sentence and
 * scales with its container) instead of rotated spans; the slow spin is plain CSS and speeds up a
 * little on hover; it is decorative and stands still under prefers-reduced-motion.
 */
import { useId } from 'react'

export default function CircularText({ text, className = '' }) {
  const id = useId().replace(/:/g, '')
  return (
    <svg className={`circular-text ${className}`} viewBox="0 0 300 300" aria-hidden="true">
      <defs>
        <path id={`c${id}`} d="M 150,150 m -132,0 a 132,132 0 1,1 264,0 a 132,132 0 1,1 -264,0" />
      </defs>
      <text className="circular-text__text">
        <textPath href={`#c${id}`} textLength="826" lengthAdjust="spacing">{text}</textPath>
      </text>
    </svg>
  )
}
