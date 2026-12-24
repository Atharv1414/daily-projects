/*
 * PullSlider, adapted from the React Bits ElasticSlider:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/Components/ElasticSlider
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes for Patchwell: the control is a native range input, so the keyboard, touch and screen
 * readers work as they always do. What is kept is the rubber band: pull past either end and the
 * track stretches, then springs back. With prefers-reduced-motion it never stretches.
 */
import { animate } from 'motion/react'
import { useEffect, useRef } from 'react'

const LIMIT = 28

/** Resistance that grows with distance and never passes `limit`. */
export const rubber = (distance, limit = LIMIT) => 2 * (1 / (1 + Math.exp(-distance / limit)) - 0.5) * limit

export default function PullSlider({ value, onChange, onGrab, onLetGo, label, valueText, from, to }) {
  const root = useRef(null)
  const stretch = useRef(0)
  const spring = useRef(null)

  useEffect(() => () => spring.current?.stop(), [])

  const set = (amount) => {
    stretch.current = amount
    root.current?.style.setProperty('--pull', `${amount.toFixed(1)}px`)
  }

  const onPointerMove = (event) => {
    if (event.buttons === 0) return
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches !== false) return
    const box = event.currentTarget.getBoundingClientRect()
    const past = event.clientX > box.right ? event.clientX - box.right : Math.min(0, event.clientX - box.left)
    set(Math.sign(past) * rubber(Math.abs(past)))
  }

  const release = () => {
    onLetGo?.()
    if (stretch.current === 0) return
    spring.current = animate(stretch.current, 0, { type: 'spring', stiffness: 420, damping: 14, onUpdate: set })
  }

  return (
    <div className="pull" ref={root}>
      <span className="pull__end" aria-hidden="true">{from}</span>
      <input
        type="range"
        min="0"
        max="100"
        value={value}
        aria-label={label}
        aria-valuetext={valueText}
        style={{ '--at': `${value}%` }}
        onChange={(event) => onChange(Number(event.target.value))}
        onPointerDown={() => {
          spring.current?.stop()
          onGrab?.()
        }}
        onPointerMove={onPointerMove}
        onPointerUp={release}
        onPointerCancel={release}
      />
      <span className="pull__end" aria-hidden="true">{to}</span>
    </div>
  )
}
