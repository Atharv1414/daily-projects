import { useMemo, useState } from 'react'
import { useBasket } from '../components/Basket.jsx'
import CountUp from '../components/bits/CountUp.jsx'
import TinStack from '../components/TinStack.jsx'
import { biggestTinsOnly, cheapestTins, litresNeeded, readRoom, roomArea, SURFACES } from '../lib/calculator.js'
import { colourBySlug, COLOURS, finishById, FINISHES, litresLabel, money } from '../lib/catalogue.js'
import { replaceQuery } from '../lib/router.js'

const FIELDS = [
  ['length', 'Room length', 'm', '0.1'],
  ['width', 'Room width', 'm', '0.1'],
  ['height', 'Ceiling height', 'm', '0.05'],
  ['doors', 'Doors', '', '1'],
  ['windows', 'Windows', '', '1'],
  ['windowWidth', 'Window width', 'm', '0.05'],
  ['windowHeight', 'Window height', 'm', '0.05'],
]

const DEFAULTS = { length: '4.2', width: '3.6', height: '2.4', doors: '1', windows: '1', windowWidth: '1.2', windowHeight: '1.2', ceiling: 'no', surface: 'repaint', finish: 'chalk-matt', colour: '' }

export default function Calculator({ query }) {
  const { dispatch } = useBasket()
  const [form, setForm] = useState(() => {
    const start = { ...DEFAULTS }
    for (const key of Object.keys(DEFAULTS)) if (query[key] !== undefined) start[key] = query[key]
    if (!SURFACES[start.surface]) start.surface = 'repaint'
    if (!finishById(start.finish) || start.finish === 'masonry') start.finish = 'chalk-matt'
    if (start.colour && !colourBySlug(start.colour)) start.colour = ''
    return start
  })
  const [added, setAdded] = useState('')
  const set = (key, value) => {
    const next = { ...form, [key]: value }
    setForm(next)
    setAdded('')
    replaceQuery('/calculator', next)
  }

  const { room, errors } = readRoom(form)
  const valid = Object.keys(errors).length === 0
  const finish = finishById(form.finish)
  const surface = SURFACES[form.surface]
  const result = useMemo(() => {
    if (!valid) return null
    const area = roomArea(room)
    const litres = litresNeeded({ area: area.total, coverage: finish.coverage, coats: surface.coats, mist: surface.mist })
    return { area, litres, best: cheapestTins(finish.sizes, litres), naive: biggestTinsOnly(finish.sizes, litres) }
  }, [valid, room, finish, surface])
  const colour = colourBySlug(form.colour)

  const addAll = () => {
    for (const pack of result.best.packs) dispatch({ type: 'add', slug: colour.slug, finishId: finish.id, litres: pack.litres, qty: pack.count })
    setAdded(`Added ${result.best.tins} tin${result.best.tins === 1 ? '' : 's'} of ${colour.name} to your basket.`)
  }

  return (
    <section className="page calculator">
      <h1>How much paint do I need?</h1>
      <p className="lede">Measure the room, tell us about the walls, and we’ll work out the litres and the cheapest mix of tins. Your answers stay in the address bar, so you can bookmark the room.</p>
      <div className="calculator__layout">
        <form className="calc-form" onSubmit={(e) => e.preventDefault()} noValidate aria-label="Room measurements">
          {!valid && (
            <div className="error-summary" role="alert">
              <h2>Check these measurements</h2>
              <ul>{Object.entries(errors).map(([field, message]) => <li key={field}><a href={`#calc-${field}`} onClick={(e) => { e.preventDefault(); document.getElementById(`calc-${field}`)?.focus() }}>{FIELDS.find((f) => f[0] === field)[1]}: {message}</a></li>)}</ul>
            </div>
          )}
          <div className="calc-form__grid">
            {FIELDS.map(([key, label, unit, step]) => (
              <div key={key} className={`field ${errors[key] ? 'field--error' : ''}`}>
                <label htmlFor={`calc-${key}`}>{label}{unit && <span className="muted"> ({unit})</span>}</label>
                {errors[key] && <p className="field__error" id={`calc-${key}-error`}>{errors[key]}</p>}
                <input id={`calc-${key}`} type="number" inputMode="decimal" step={step} value={form[key]}
                  aria-invalid={errors[key] ? 'true' : undefined} aria-describedby={errors[key] ? `calc-${key}-error` : undefined}
                  onChange={(e) => set(key, e.target.value)} />
              </div>
            ))}
          </div>
          <label className="check">
            <input type="checkbox" checked={form.ceiling === 'yes'} onChange={(e) => set('ceiling', e.target.checked ? 'yes' : 'no')} /> Paint the ceiling too
          </label>
          <fieldset>
            <legend>The walls now</legend>
            {Object.entries(SURFACES).map(([id, s]) => (
              <label key={id} className="option">
                <input type="radio" name="surface" value={id} checked={form.surface === id} onChange={() => set('surface', id)} />
                <span>{s.label} <span className="muted">({s.mist ? 'mist coat + ' : ''}{s.coats} coats)</span></span>
              </label>
            ))}
          </fieldset>
          <div className="calc-form__grid">
            <div className="field">
              <label htmlFor="calc-finish">Finish</label>
              <select id="calc-finish" value={form.finish} onChange={(e) => set('finish', e.target.value)}>
                {FINISHES.filter((f) => f.id !== 'masonry').map((f) => <option key={f.id} value={f.id}>{f.name} ({f.coverage} m² per litre)</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="calc-colour">Colour</label>
              <select id="calc-colour" value={form.colour} onChange={(e) => set('colour', e.target.value)}>
                <option value="">Not chosen yet</option>
                {COLOURS.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}
              </select>
            </div>
          </div>
        </form>

        <aside className="result" aria-live="polite" aria-labelledby="result-title">
          <h2 id="result-title">You need</h2>
          {result ? (
            <>
              <p className="result__litres"><CountUp to={result.litres} decimals={1} suffix=" litres" /></p>
              <p className="muted">
                {result.area.net} m² of wall{result.area.ceiling ? ` and ${result.area.ceiling} m² of ceiling` : ''} after taking off {result.area.openings} m² of doors and windows,
                {' '}{surface.mist ? 'a mist coat and ' : ''}{surface.coats} coats of {finish.name}, plus 10% for the tray and the roller.
              </p>
              <TinStack packs={result.best.packs} hex={colour?.hex} />
              <table className="result__table">
                <caption className="visually-hidden">Tin options compared</caption>
                <thead><tr><th scope="col">Buy</th><th scope="col">Tins</th><th scope="col">Left over</th><th scope="col">Cost</th></tr></thead>
                <tbody>
                  <tr className="result__best">
                    <th scope="row">{result.best.packs.map((p) => `${p.count} × ${litresLabel(p.litres)}`).join(' + ')}</th>
                    <td>{result.best.tins}</td><td>{litresLabel(result.best.spare || 0)}</td><td>{money(result.best.cost)}</td>
                  </tr>
                  <tr>
                    <th scope="row">Only the biggest tins: {result.naive.packs.map((p) => `${p.count} × ${litresLabel(p.litres)}`).join('')}</th>
                    <td>{result.naive.tins}</td><td>{litresLabel(result.naive.spare || 0)}</td><td>{money(result.naive.cost)}</td>
                  </tr>
                </tbody>
              </table>
              {result.naive.cost > result.best.cost && <p className="result__saving">The mix saves {money(result.naive.cost - result.best.cost)}.</p>}
              {colour ? (
                <button type="button" className="button" onClick={addAll}>Add these tins of {colour.name}</button>
              ) : (
                <p className="muted">Choose a colour to add these tins to your basket.</p>
              )}
              <p role="status" className="buy__added">{added && <>{added} <a href="#/basket">View basket</a></>}</p>
            </>
          ) : (
            <p className="muted">Fix the measurements on the left to see an answer.</p>
          )}
        </aside>
      </div>
    </section>
  )
}
