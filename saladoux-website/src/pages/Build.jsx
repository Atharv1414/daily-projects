import { useState } from 'react'
import AllergyNote from '../components/AllergyNote.jsx'
import Bowl from '../components/Bowl.jsx'
import DietFilter from '../components/DietFilter.jsx'
import DietTags from '../components/DietTags.jsx'
import { bowlDiets, bowlPrice, EMPTY_BOWL, setSize, sizeById, suits, toggleIn, toggleSalad, validateBowl } from '../lib/bowl.js'
import { PROTEINS, SALADS, SIDES, SIZES } from '../lib/cafe.js'
import { money } from '../lib/money.js'
import { dispatch } from '../lib/store.js'

const TOPPING = { 'harissa-chicken': 'chicken', tofu: 'tofu' }

export default function Build() {
  const [bowl, setBowl] = useState(EMPTY_BOWL)
  const [diet, setDiet] = useState('')
  const [errors, setErrors] = useState([])
  const [added, setAdded] = useState(false)
  const size = sizeById(bowl.size)
  const full = bowl.salads.length >= size.salads
  const update = (next) => {
    setBowl(next)
    setAdded(false)
    if (errors.length) setErrors(validateBowl(next))
  }

  const surprise = () => {
    const pool = SALADS.filter((s) => suits(s, diet)).map((s) => s.id)
    const picked = []
    while (picked.length < Math.min(size.salads, pool.length)) {
      const s = pool[Math.floor(Math.random() * pool.length)]
      if (!picked.includes(s)) picked.push(s)
    }
    update({ ...bowl, salads: picked })
  }

  const add = () => {
    const problems = validateBowl(bowl)
    setErrors(problems)
    if (problems.length) {
      requestAnimationFrame(() => document.getElementById('bowl-errors')?.focus())
      return
    }
    dispatch({ type: 'addBowl', bowl })
    setBowl(EMPTY_BOWL)
    setAdded(true)
  }

  return (
    <div className="page">
      <header className="page__head">
        <h1 tabIndex={-1}>Build a bowl</h1>
        <p>Choose a size, then fill it from today&rsquo;s counter. The counter changes every day, so this is a guide to what you might find.</p>
      </header>
      <div className="builder">
        <div className="builder__steps">
          <fieldset className="card">
            <legend><span className="step-n">1</span> Size</legend>
            <div className="radio-cards radio-cards--row">
              {SIZES.map((s) => (
                <label key={s.id} className="radio-card">
                  <input type="radio" name="size" value={s.id} checked={bowl.size === s.id} onChange={() => update(setSize(bowl, s.id))} />
                  <span className="radio-card__title">{s.name}</span>
                  <span className="radio-card__meta">{s.salads} salads · {money(s.price)}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <fieldset className="card" aria-describedby="salad-count">
            <legend><span className="step-n">2</span> Salads</legend>
            <div className="builder__row">
              <p id="salad-count" className="count" aria-live="polite">{bowl.salads.length} of {size.salads} chosen</p>
              <button type="button" className="link-button" onClick={surprise}>Surprise me</button>
            </div>
            <DietFilter value={diet} onChange={setDiet} name="build-diet" />
            <ul className="pick-grid">
              {SALADS.filter((s) => suits(s, diet) || bowl.salads.includes(s.id)).map((s) => {
                const on = bowl.salads.includes(s.id)
                return (
                  <li key={s.id}>
                    <label className={`pick${on ? ' pick--on' : ''}${!on && full ? ' pick--off' : ''}`}>
                      <input type="checkbox" checked={on} disabled={!on && full} onChange={() => update(toggleSalad(bowl, s.id))} />
                      <span className="pick__swatch" style={{ background: s.colour }} aria-hidden="true" />
                      <span className="pick__name">{s.name}</span>
                      <DietTags diets={s.diet} className="diet-tags--small" />
                    </label>
                  </li>
                )
              })}
            </ul>
          </fieldset>

          <fieldset className="card">
            <legend><span className="step-n">3</span> Extras <span className="muted">(optional)</span></legend>
            <ul className="extra-list">
              {[...PROTEINS.map((p) => ['proteins', p]), ...SIDES.map((p) => ['sides', p])].map(([field, p]) => (
                <li key={p.id}>
                  <label className="check">
                    <input type="checkbox" checked={bowl[field].includes(p.id)} onChange={() => update(toggleIn(bowl, field, p.id))} />
                    <span>{p.name} <span className="muted">+{money(p.price)}</span></span>
                  </label>
                </li>
              ))}
            </ul>
          </fieldset>

          <AllergyNote />
        </div>

        <aside className="card builder__summary" aria-labelledby="summary-heading">
          <h2 id="summary-heading">Your bowl</h2>
          <Bowl
            salads={bowl.salads}
            slots={size.salads}
            toppings={bowl.proteins.map((p) => TOPPING[p])}
            title={bowl.salads.length ? `Bowl with ${bowl.salads.length} of ${size.salads} salads chosen` : `Empty ${size.name.toLowerCase()} bowl`}
          />
          <DietTags diets={bowlDiets(bowl)} />
          {errors.length ? (
            <div id="bowl-errors" className="error-summary" role="alert" tabIndex={-1}>
              <h3>Nearly there</h3>
              <ul>{errors.map((e) => <li key={e}>{e}</li>)}</ul>
            </div>
          ) : null}
          <p className="builder__total">Total <strong>{money(bowlPrice(bowl))}</strong></p>
          <button type="button" className="button button--primary button--wide" onClick={add}>Add bowl to order</button>
          <p role="status" className="added">{added ? <>Bowl added to your order. <a href="#/basket">View your order</a> or build another.</> : null}</p>
        </aside>
      </div>
      <div className="builder__bar">
        <span className="builder__bar-count">{bowl.salads.length}/{size.salads} salads · <strong>{money(bowlPrice(bowl))}</strong></span>
        <a className="button button--small" href="#summary-heading" onClick={(e) => { e.preventDefault(); document.getElementById('summary-heading')?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }}>See your bowl</a>
      </div>
    </div>
  )
}
