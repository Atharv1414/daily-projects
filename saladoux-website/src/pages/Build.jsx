import { useEffect, useMemo, useState } from 'react'
import { Bowl, Platter } from '../art/Dishes.jsx'
import { dispatch, setDraft, useOrder } from '../basket.js'
import { Allergens, DietFilter, DietTags } from '../components/Diet.jsx'
import { CAFE } from '../lib/cafe.js'
import { bowlParts, bowlPrice, bowlProblem, EMPTY_BOWL, isFull, nextSize, setSize, toggleSalad, toggleTopping } from '../lib/bowl.js'
import { find, isOn, ofKind, sharedAllergens, sharedDiets, suits } from '../lib/menu.js'
import { money } from '../lib/money.js'
import { useRouter } from '../router.jsx'
import { useShop } from '../shop.jsx'

/** Links from the home page can open the builder with a size or a first salad already chosen. */
function fromLink(menu, draft, { size, add }) {
  let bowl = draft
  if (find(menu, size)?.kind === 'size') bowl = setSize(menu, bowl, size)
  if (find(menu, add)?.kind === 'salad' && !bowl.salads.includes(add)) bowl = toggleSalad(menu, bowl, add)
  return bowl
}

export default function Build() {
  const { menu, paused } = useShop()
  const { query, go } = useRouter()
  const { draft: saved } = useOrder()
  // A size that no longer exists would leave nothing to fill, so go back to the usual one.
  const draft = useMemo(() => (find(menu, saved.size)?.kind === 'size' ? saved : EMPTY_BOWL), [menu, saved])
  const [diet, setDiet] = useState('')
  const [tried, setTried] = useState(false)

  useEffect(() => {
    if (query.size || query.add) {
      setDraft(fromLink(menu, draft, query))
      const { size: _size, add: _add, ...rest } = query
      const left = new URLSearchParams(rest).toString()
      go(`/order${left ? `?${left}` : ''}`, { replace: true })
    }
  }, [query, menu, draft, go])

  // Drop anything that has left the menu since the bowl was started.
  const bowl = { ...draft, salads: draft.salads.filter((id) => isOn(find(menu, id))), toppings: draft.toppings.filter((id) => isOn(find(menu, id))) }
  const size = find(menu, bowl.size)
  const full = isFull(menu, bowl)
  const bigger = nextSize(menu, bowl)
  const problem = bowlProblem(menu, bowl)
  const parts = bowlParts(menu, bowl)
  const price = bowlPrice(menu, bowl)
  const chosen = `${bowl.salads.length} of ${size.salads}`

  const add = () => {
    if (problem) {
      setTried(true)
      document.getElementById('salads-heading').scrollIntoView({ block: 'start' })
      return
    }
    dispatch({ type: 'addBowl', bowl })
    setDraft({ ...EMPTY_BOWL, size: bowl.size })
    const slot = new URLSearchParams(Object.entries(query).filter(([k]) => ['date', 'time'].includes(k))).toString()
    go(`/checkout${slot ? `?${slot}` : ''}`)
  }

  return (
    <div className="wrap page build">
      <div className="build__main">
        <header className="page__head">
          <h1 tabIndex={-1}>Build a bowl</h1>
          <p>Order it here, pay by card and collect it from {CAFE.street}. We don’t deliver.</p>
        </header>

        <fieldset className="build__sizes">
          <legend>How hungry are you?</legend>
          <div className="options">
            {ofKind(menu, 'size').map((s) => (
              <label key={s.id} className="option">
                <input type="radio" name="size" value={s.id} checked={bowl.size === s.id} disabled={!isOn(s)} onChange={() => setDraft(setSize(menu, bowl, s.id))} />
                <span><b>{s.name}</b> {s.salads} salads <span className="option__price">{money(s.price)}</span></span>
              </label>
            ))}
          </div>
        </fieldset>

        <section aria-labelledby="salads-heading">
          <div className="build__bar">
            <h2 id="salads-heading">Pick your salads</h2>
            <DietFilter value={diet} onChange={setDiet} />
          </div>
          <p className={`build__hint${tried && problem ? ' build__hint--alert' : ''}`} role="status">
            {full ? (
              <>Your {size.name.toLowerCase()} bowl is full.{bigger ? <> <button type="button" className="text-button" onClick={() => setDraft(setSize(menu, bowl, bigger.id))}>Go up to {bigger.name.toLowerCase()} for {money(bigger.price - size.price)} more</button></> : null}</>
            ) : (tried && problem) || `${chosen} chosen`}
          </p>
          <ul className="picks">
            {ofKind(menu, 'salad').filter((s) => suits(s, diet) || bowl.salads.includes(s.id)).map((s) => {
              const on = bowl.salads.includes(s.id)
              const out = !isOn(s)
              return (
                <li key={s.id}>
                  <label className="pick">
                    <input type="checkbox" checked={on} disabled={out || (full && !on)} onChange={() => setDraft(toggleSalad(menu, bowl, s.id))} />
                    <span className="pick__card">
                      <Platter id={s.id} />
                      <span className="pick__name">{s.name} <DietTags diet={s.diet} /></span>
                      {out ? <span className="out">Sold out today</span> : null}
                    </span>
                  </label>
                </li>
              )
            })}
          </ul>
        </section>

        <fieldset className="build__toppings">
          <legend>Add to your bowl <span className="muted">if you like</span></legend>
          <div className="options">
            {ofKind(menu, 'topping').map((t) => (
              <label key={t.id} className="option">
                <input type="checkbox" checked={bowl.toppings.includes(t.id)} disabled={!isOn(t)} onChange={() => setDraft(toggleTopping(bowl, t.id))} />
                <span><b>{t.name}</b> <DietTags diet={t.diet} /> <span className="option__price">{isOn(t) ? money(t.price) : 'Sold out'}</span></span>
              </label>
            ))}
          </div>
        </fieldset>
      </div>

      <section className="summary" aria-labelledby="bowl-heading">
        <h2 id="bowl-heading" className="summary__title">Your bowl</h2>
        <Bowl salads={bowl.salads} size={size.salads} toppings={bowl.toppings} label={`${size.name} bowl, ${chosen} salads chosen`} />
        <div className="summary__detail">
          {parts.length ? <ul className="plain">{parts.map((p) => <li key={p.id}>{p.name}</li>)}</ul> : <p>Tap a salad and it goes in here.</p>}
          {parts.length ? <p className="summary__diets"><DietTags diet={sharedDiets(parts)} /></p> : null}
          {parts.length ? <Allergens list={sharedAllergens(parts)} /> : null}
        </div>
        <div className="summary__go">
          <p className="summary__count" aria-hidden="true">{chosen}</p>
          <button type="button" className="button button--wide" onClick={add} disabled={paused}>Add to order <span>{money(price)}</span></button>
        </div>
      </section>
    </div>
  )
}
