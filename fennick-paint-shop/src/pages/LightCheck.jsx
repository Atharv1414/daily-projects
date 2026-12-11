import { useState } from 'react'
import { colourBySlug, COLOURS } from '../lib/catalogue.js'
import { ASPECTS, TIMES, underLight } from '../lib/colour.js'
import { replaceQuery } from '../lib/router.js'

const MAX = 3

export function parseSelection(text) {
  const slugs = String(text ?? '').split(',').map((s) => s.trim()).filter((s) => colourBySlug(s))
  return [...new Set(slugs)].slice(0, MAX)
}

/** Side-by-side: up to three colours, each shown in every aspect and time of day. */
export default function LightCheck({ query }) {
  const [selected, setSelected] = useState(() => {
    const parsed = parseSelection(query.c)
    return parsed.length ? parsed : ['fog-bell', 'sail-canvas']
  })
  const [bulb, setBulb] = useState(query.bulb === 'cool' ? 'cool' : 'warm')
  const save = (next, nextBulb = bulb) => {
    setSelected(next)
    replaceQuery('/light', { c: next.join(','), bulb: nextBulb === 'warm' ? undefined : nextBulb })
  }
  const available = COLOURS.filter((c) => !selected.includes(c.slug))
  return (
    <section className="page light-check">
      <h1>Light check</h1>
      <p className="lede">
        Paint has no colour of its own until light hits it. Pick up to three colours and see how each one shifts with the way the
        window faces and the time of day. The address bar remembers your picks, so you can send the comparison to someone.
      </p>
      <div className="light-check__picker">
        <label>
          Add a colour
          <select value="" disabled={selected.length >= MAX} onChange={(e) => e.target.value && save([...selected, e.target.value])}>
            <option value="">{selected.length >= MAX ? 'Three is the most at once' : 'Choose…'}</option>
            {available.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}
          </select>
        </label>
        <fieldset className="segmented">
          <legend>Evening bulbs</legend>
          <div className="segmented__options">
            {['warm', 'cool'].map((b) => (
              <label key={b}>
                <input type="radio" name="bulb" value={b} checked={bulb === b} onChange={() => { setBulb(b); save(selected, b) }} />
                <span>{b === 'warm' ? 'Warm white' : 'Cool white'}</span>
              </label>
            ))}
          </div>
        </fieldset>
      </div>
      {selected.length === 0 ? (
        <div className="empty"><h2>Nothing to compare yet</h2><p>Add a colour above to start.</p></div>
      ) : (
        <ul className="light-grid">
          {selected.map((slug) => {
            const c = colourBySlug(slug)
            return (
              <li key={slug} className="light-grid__colour" aria-labelledby={`lc-${slug}`}>
                <header>
                  <h2 id={`lc-${slug}`}><a href={`#/colour/${slug}`}>{c.name}</a></h2>
                  <button type="button" className="link-button" onClick={() => save(selected.filter((s) => s !== slug))} aria-label={`Remove ${c.name}`}>Remove</button>
                </header>
                <table>
                  <caption className="visually-hidden">{c.name} by window direction and time of day</caption>
                  <thead>
                    <tr><th scope="col"><span className="visually-hidden">Window faces</span></th>{Object.entries(TIMES).map(([id, t]) => <th key={id} scope="col">{t.label.replace(' lamps on', '')}</th>)}</tr>
                  </thead>
                  <tbody>
                    {Object.entries(ASPECTS).map(([aspect, a]) => (
                      <tr key={aspect}>
                        <th scope="row">{a.label.replace('-facing', '')}</th>
                        {Object.keys(TIMES).map((time) => {
                          const seen = underLight(c.hex, { aspect, time, bulb })
                          return (
                            <td key={time}>
                              <span className="tile" style={{ background: seen }} aria-hidden="true" />
                              <span className="tile__hex"><span className="visually-hidden">{`${a.label}, ${TIMES[time].label}: appears as `}</span>{seen.toUpperCase()}</span>
                            </td>
                          )
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
