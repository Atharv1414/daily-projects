import { useState } from 'react'
import Chip from '../components/Chip.jsx'
import { FAMILIES, filterColours, LIGHTNESS, SORTS } from '../lib/catalogue.js'
import { replaceQuery } from '../lib/router.js'

export default function Colours({ query }) {
  const [state, setState] = useState(() => ({
    family: FAMILIES.some((f) => f.id === query.family) ? query.family : 'all',
    lightness: LIGHTNESS[query.lightness] ? query.lightness : 'any',
    sort: SORTS[query.sort] ? query.sort : 'card',
    q: query.q ?? '',
  }))
  const update = (patch) => {
    const next = { ...state, ...patch }
    setState(next)
    replaceQuery('/colours', {
      family: next.family === 'all' ? undefined : next.family,
      lightness: next.lightness === 'any' ? undefined : next.lightness,
      sort: next.sort === 'card' ? undefined : next.sort,
      q: next.q || undefined,
    })
  }
  const colours = filterColours(state)
  return (
    <section className="page colours">
      <h1>The colour card</h1>
      <p className="lede">Thirty colours. Filter by family or by how light they are; the address bar keeps your choices so you can send them to someone.</p>
      <form className="filters" onSubmit={(e) => e.preventDefault()} aria-label="Filter colours">
        <fieldset className="filters__families">
          <legend>Family</legend>
          {[{ id: 'all', label: 'All' }, ...FAMILIES].map((f) => (
            <label key={f.id} className="pill">
              <input type="radio" name="family" value={f.id} checked={state.family === f.id} onChange={() => update({ family: f.id })} />
              <span>{f.label}</span>
            </label>
          ))}
        </fieldset>
        <div className="filters__row">
          <label>
            Lightness
            <select value={state.lightness} onChange={(e) => update({ lightness: e.target.value })}>
              {Object.entries(LIGHTNESS).map(([id, l]) => <option key={id} value={id}>{l.label}</option>)}
            </select>
          </label>
          <label>
            Sort
            <select value={state.sort} onChange={(e) => update({ sort: e.target.value })}>
              {Object.entries(SORTS).map(([id, s]) => <option key={id} value={id}>{s.label}</option>)}
            </select>
          </label>
          <label>
            Search
            <input type="search" value={state.q} placeholder="harbour, door, warm…" onChange={(e) => update({ q: e.target.value })} />
          </label>
        </div>
      </form>
      <p className="colours__count" aria-live="polite">{colours.length} colour{colours.length === 1 ? '' : 's'}</p>
      {colours.length ? (
        <ul className="chip-grid">
          {colours.map((c) => <li key={c.slug}><Chip colour={c} href={`#/colour/${c.slug}`} /></li>)}
        </ul>
      ) : (
        <div className="empty">
          <h2>No colours match</h2>
          <p>Try another family or lightness, or clear the search.</p>
          <button type="button" className="button" onClick={() => update({ family: 'all', lightness: 'any', q: '' })}>Show every colour</button>
        </div>
      )}
    </section>
  )
}
