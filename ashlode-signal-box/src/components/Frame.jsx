import { useRef } from 'react'
import { LEVERS } from '../box/levers.js'
import { isPulled } from '../box/locking.js'

/** The fourteen levers. Tab reaches the frame, the arrow keys walk along it, and Enter or Space works a lever. */
export default function Frame({ box, answer, next, onPull, onLook }) {
  const row = useRef(null)
  const current = useRef(1)

  const walk = (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    const to = step ? current.current + step : { Home: 1, End: LEVERS.length }[event.key]
    if (!to || to > LEVERS.length) return
    event.preventDefault()
    row.current.querySelector(`[data-lever="${to}"]`).focus()
  }

  const stopping = new Set(answer && !answer.moved ? answer.by.map((b) => b.n) : [])
  return (
    <div className="frame" role="group" aria-label="Lever frame. Use the left and right arrow keys to move along it." ref={row} onKeyDown={walk}>
      {LEVERS.map(({ n, kind, name }) => {
        const pulled = isPulled(box.frame, n)
        const refused = answer && !answer.moved && answer.n === n
        return (
          <button
            type="button"
            key={n}
            data-lever={n}
            aria-pressed={pulled}
            className={['lever', `lever--${kind}`, pulled && 'lever--pulled', refused && 'lever--refused', stopping.has(n) && 'lever--stopping', next === n && 'lever--next'].filter(Boolean).join(' ')}
            onClick={() => onPull(n)}
            onFocus={() => {
              current.current = n
              onLook(n)
            }}
            onPointerEnter={() => onLook(n)}
          >
            <span className="visually-hidden">Lever </span>
            <span className="lever__slot">
              <span className="lever__arm" key={refused ? answer.count : 'still'}><span className="lever__plate">{n}</span></span>
            </span>
            {' '}
            <span className="lever__name">{name}</span>
          </button>
        )
      })}
    </div>
  )
}
