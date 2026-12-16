import { useState } from 'react'
import Ball from '../components/Ball.jsx'
import { addBalls, MAX_BALLS, useBasket } from '../lib/basket.js'
import { buildHash } from '../lib/router.js'
import { BALL, lightness, pounds, SHADES, tone } from '../lib/yarn.js'

const TONES = [['', 'All'], ['light', 'Light'], ['mid', 'Mid'], ['dark', 'Dark']]
const KINDS = [['', 'All'], ['undyed', 'Undyed'], ['dyed', 'Dyed']]

export default function Yarn({ query }) {
  const basket = useBasket()
  const [message, setMessage] = useState('')
  const [grey, setGrey] = useState(false)
  const shown = SHADES.filter((s) =>
    (!query.tone || tone(s.hex) === query.tone) && (!query.kind || (query.kind === 'dyed') === s.dyed))
  const links = (label, key, options) => (
    <div className="filter">
      <span id={`by-${key}`}>{label}</span>
      <ul aria-labelledby={`by-${key}`}>
        {options.map(([value, text]) => (
          <li key={text}><a href={buildHash('/yarn', { ...query, [key]: value })} aria-current={(query[key] ?? '') === value ? 'true' : undefined}>{text}</a></li>
        ))}
      </ul>
    </div>
  )
  return (
    <div className="page">
      <h1 tabIndex={-1}>Yarn</h1>
      <p className="lead">
        One wool, spun two-ply and a little hairy so the stitches hold on to each other. {BALL.grams} g balls of {BALL.metres} m,{' '}
        {pounds(BALL.pence)} each.
      </p>
      <div className="filters">
        {links('How light', 'tone', TONES)}
        {links('Colour from', 'kind', KINDS)}
        <label className="check"><input type="checkbox" checked={grey} onChange={(e) => setGrey(e.target.checked)} /> Show in grey</label>
      </div>
      <p className="hint">Two shades that look the same in grey will blur together in a pattern, however different the colours are.</p>
      <p className="sr-only" role="status">{message}</p>
      {shown.length === 0
        ? <p className="empty">We have no shade like that. <a href="#/yarn">See all eighteen</a>.</p>
        : (
          <ul className={`yarns${grey ? ' yarns--grey' : ''}`}>
            {shown.map((s) => {
              const held = basket.find((i) => i.shade === s.id)?.balls ?? 0
              return (
                <li key={s.id}>
                  <Ball hex={s.hex} />
                  <div>
                    <h2>{s.name}</h2>
                    <p>{s.note}</p>
                    <p className="yarns__meta">{s.dyed ? 'Dyed' : 'Undyed'}, lightness {Math.round(lightness(s.hex))} of 100</p>
                    <button
                      type="button" className="button button--quiet" aria-label={`Add a ball of ${s.name}`} disabled={held >= MAX_BALLS}
                      onClick={() => { addBalls(s.id); setMessage(`${s.name} added. ${held + 1} in your basket.`) }}
                    >
                      Add a ball{held > 0 && <span className="yarns__held">{held} in basket</span>}
                    </button>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
    </div>
  )
}
