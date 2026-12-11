import { useState } from 'react'
import { useBasket } from '../components/Basket.jsx'
import Chip from '../components/Chip.jsx'
import RoomPreview from '../components/RoomPreview.jsx'
import { colourBySlug, COLOURS, FAMILIES, finishById, FINISHES, litresLabel, money, TESTER } from '../lib/catalogue.js'
import { ASPECTS, BULBS, lrvContrast, sceneLight, TIMES } from '../lib/colour.js'
import { replaceQuery } from '../lib/router.js'
import NotFound from './NotFound.jsx'

const TRIMS = ['net-loft-white', 'salt-crust', 'quay-stone', 'winch-house', 'lamp-black']

/** Suggested pairings: colours that sit well beside this one and still pass the 30-point LRV guidance. */
export function pairingsFor(colour) {
  return COLOURS.filter((c) => c.slug !== colour.slug && lrvContrast(c.hex, colour.hex).meetsGuidance)
    .sort((a, b) => Number(['whites', 'neutrals', 'greys', 'darks'].includes(b.family)) - Number(['whites', 'neutrals', 'greys', 'darks'].includes(a.family)) || Math.abs(50 - a.lrv) - Math.abs(50 - b.lrv))
    .slice(0, 4)
}

export default function Colour({ params, query }) {
  const colour = colourBySlug(params.slug)
  if (!colour) return <NotFound />
  return <ColourPage colour={colour} query={query} />
}

function ColourPage({ colour, query }) {
  const { dispatch } = useBasket()
  const [finishId, setFinishId] = useState(finishById(query.finish) ? query.finish : 'chalk-matt')
  const finish = finishById(finishId)
  const [litres, setLitres] = useState(() => {
    const wanted = Number(query.size)
    return finish.sizes.some((s) => s.litres === wanted) ? wanted : finish.sizes[1]?.litres ?? finish.sizes[0].litres
  })
  const [qty, setQty] = useState(1)
  const [scene, setScene] = useState({
    aspect: ASPECTS[query.aspect] ? query.aspect : 'north',
    time: TIMES[query.time] ? query.time : 'midday',
    bulb: BULBS[query.bulb] ? query.bulb : 'warm',
  })
  const [trimSlug, setTrimSlug] = useState(TRIMS.includes(query.trim) ? query.trim : 'net-loft-white')
  const [added, setAdded] = useState('')
  const trim = colourBySlug(trimSlug)
  const size = finish.sizes.find((s) => s.litres === litres) ?? finish.sizes[0]
  const contrast = lrvContrast(colour.hex, trim.hex)
  const light = sceneLight(scene)

  const sync = (patch) => {
    const next = { finish: finishId, size: size.litres, ...scene, trim: trimSlug, ...patch }
    replaceQuery(`/colour/${colour.slug}`, next)
  }
  const chooseFinish = (id) => {
    const f = finishById(id)
    const nextLitres = f.sizes.some((s) => s.litres === litres) ? litres : f.sizes[Math.min(1, f.sizes.length - 1)].litres
    setFinishId(id)
    setLitres(nextLitres)
    sync({ finish: id, size: nextLitres })
  }
  const chooseScene = (patch) => {
    setScene({ ...scene, ...patch })
    sync(patch)
  }
  const add = (event) => {
    event.preventDefault()
    dispatch({ type: 'add', slug: colour.slug, finishId, litres: size.litres, qty })
    setAdded(`${qty} × ${litresLabel(size.litres)} ${finish.name} in ${colour.name} added to your basket.`)
  }
  const addTester = () => {
    dispatch({ type: 'add', slug: colour.slug, finishId: 'tester', litres: TESTER.litres, qty: 1 })
    setAdded(`A ${colour.name} tester pot was added to your basket.`)
  }
  const family = FAMILIES.find((f) => f.id === colour.family)

  return (
    <article className="page colour-page">
      <nav aria-label="Breadcrumb" className="crumbs">
        <a href="#/colours">Colour card</a> <span aria-hidden="true">/</span> <a href={`#/colours?family=${colour.family}`}>{family.label}</a>
      </nav>
      <div className="colour-page__top">
        <div className="colour-page__swatch" style={{ background: colour.hex }}>
          <span className="colour-page__tag">{colour.number}</span>
          <span className="colour-page__tag">{colour.hex.toUpperCase()}</span>
        </div>
        <div className="colour-page__intro">
          <h1>{colour.name}</h1>
          <p className="lede">{colour.story}</p>
          <dl className="facts">
            <div><dt>Light reflectance</dt><dd>LRV {colour.lrv}</dd></div>
            <div><dt>Family</dt><dd>{family.label}</dd></div>
          </dl>
          <form className="buy" onSubmit={add} aria-label={`Buy ${colour.name}`}>
            <fieldset>
              <legend>Finish</legend>
              {FINISHES.map((f) => (
                <label key={f.id} className="option">
                  <input type="radio" name="finish" value={f.id} checked={finishId === f.id} onChange={() => chooseFinish(f.id)} />
                  <span><strong>{f.name}</strong> <span className="muted">{f.use}</span></span>
                </label>
              ))}
            </fieldset>
            <div className="buy__row">
              <label>
                Size
                <select value={size.litres} onChange={(e) => { setLitres(Number(e.target.value)); sync({ size: Number(e.target.value) }) }}>
                  {finish.sizes.map((s) => <option key={s.litres} value={s.litres}>{litresLabel(s.litres)}, {money(s.price)}</option>)}
                </select>
              </label>
              <label>
                Quantity
                <input type="number" min="1" max="20" value={qty} inputMode="numeric"
                  onChange={(e) => setQty(Math.min(20, Math.max(1, Math.floor(Number(e.target.value) || 1))))} />
              </label>
            </div>
            <p className="buy__price">{money(size.price * qty)} <span className="muted">covers about {Math.round(size.litres * qty * finish.coverage)} m² per coat</span></p>
            <div className="buy__actions">
              <button className="button" type="submit">Add to basket</button>
              <button className="button button--quiet" type="button" onClick={addTester}>Tester pot, {money(TESTER.price)}</button>
            </div>
            <p className="buy__added" role="status">{added && <>{added} <a href="#/basket">View basket</a></>}</p>
          </form>
        </div>
      </div>

      <section className="light-panel" aria-labelledby="light-title">
        <div className="light-panel__controls">
          <h2 id="light-title">Light check</h2>
          <p>{ASPECTS[scene.aspect].note}</p>
          <Segmented label="Window faces" value={scene.aspect} options={Object.entries(ASPECTS).map(([id, a]) => [id, a.label.replace('-facing', '')])} onChange={(aspect) => chooseScene({ aspect })} />
          <Segmented label="Time of day" value={scene.time} options={Object.entries(TIMES).map(([id, t]) => [id, t.label])} onChange={(time) => chooseScene({ time })} />
          {scene.time === 'evening' && (
            <Segmented label="Bulbs" value={scene.bulb} options={Object.entries(BULBS).map(([id, b]) => [id, b.label])} onChange={(bulb) => chooseScene({ bulb })} />
          )}
          <label className="trim-select">
            Door and skirting
            <select value={trimSlug} onChange={(e) => { setTrimSlug(e.target.value); sync({ trim: e.target.value }) }}>
              {TRIMS.map((s) => <option key={s} value={s}>{colourBySlug(s).name}</option>)}
            </select>
          </label>
          <p className={`contrast ${contrast.meetsGuidance ? 'contrast--ok' : 'contrast--low'}`} role="status">
            {contrast.meetsGuidance
              ? `Door and wall differ by ${contrast.difference} LRV points: easy to tell apart (BS 8300 asks for 30).`
              : `Door and wall differ by only ${contrast.difference} LRV points. For people with sight loss, choose a trim at least 30 points away.`}
          </p>
        </div>
        <figure className="light-panel__room">
          <RoomPreview wall={colour.hex} trim={trim.hex} scene={scene}
            title={`${colour.name} walls with ${trim.name} woodwork in a ${ASPECTS[scene.aspect].label.toLowerCase()} room, ${TIMES[scene.time].label.toLowerCase()}`} />
          <figcaption>Light about {Math.round(light.kelvin / 100) * 100} K at {Math.round(light.level * 100)}% of bright daylight. A guide, not a promise: try a tester on two walls.</figcaption>
        </figure>
      </section>

      <section aria-labelledby="pair-title" className="pairings">
        <h2 id="pair-title">Pairs well with</h2>
        <p className="muted">Each of these is at least 30 LRV points away from {colour.name}, so the edge between them stays visible.</p>
        <ul className="chip-row">
          {pairingsFor(colour).map((c) => <li key={c.slug}><Chip colour={c} href={`#/colour/${c.slug}`} size="sm" /></li>)}
        </ul>
      </section>
    </article>
  )
}

function Segmented({ label, value, options, onChange }) {
  return (
    <fieldset className="segmented">
      <legend>{label}</legend>
      <div className="segmented__options">
        {options.map(([id, text]) => (
          <label key={id}>
            <input type="radio" name={label} value={id} checked={value === id} onChange={() => onChange(id)} />
            <span>{text}</span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}
