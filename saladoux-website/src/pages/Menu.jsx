import { useState } from 'react'
import AllergyNote from '../components/AllergyNote.jsx'
import DietFilter from '../components/DietFilter.jsx'
import DietTags from '../components/DietTags.jsx'
import Ornament from '../components/Ornament.jsx'
import BlurText from '../components/bits/BlurText.jsx'
import SpotlightCard from '../components/bits/SpotlightCard.jsx'
import { suits } from '../lib/bowl.js'
import { CAFE, DIETS, DRINKS, PROTEINS, SALADS, SIDES, SIZES } from '../lib/cafe.js'
import { money } from '../lib/money.js'
import { replaceQuery } from '../lib/router.js'
import { dispatch } from '../lib/store.js'

function AddButton({ item, onAdded }) {
  return (
    <button type="button" className="button button--small" onClick={() => { dispatch({ type: 'addExtra', id: item.id }); onAdded(item.name) }}>
      Add{' '}<span className="sr-only">{item.name}</span>
    </button>
  )
}

export default function Menu({ query }) {
  const [diet, setDiet] = useState(DIETS[query.diet] ? query.diet : '')
  const [added, setAdded] = useState('')
  const choose = (d) => {
    setDiet(d)
    replaceQuery('/menu', { diet: d })
  }
  const salads = SALADS.filter((s) => suits(s, diet))
  const onAdded = (name) => setAdded(`${name} added to your order.`)

  return (
    <div className="page">
      <header className="page__head page__head--centre">
        <p className="kicker">Saladoux · Paris Street</p>
        <h1 tabIndex={-1}>Menu</h1>
        <p>Mediterranean salads made fresh at 27 Paris Street. Choose a bowl size, fill it from the counter, and add harissa chicken, tofu or a sourdough pitta.</p>
      </header>

      <section aria-labelledby="sizes-heading" className="menu-block">
        <div className="section__title">
          <Ornament />
          <BlurText id="sizes-heading" text="Bowls" />
        </div>
        <ul className="sizes">
          {SIZES.map((s) => (
            <li key={s.id}><span className="sizes__name">{s.name}</span><span className="sizes__detail">{s.salads} salads</span><span className="price">{money(s.price)}</span></li>
          ))}
        </ul>
        <a className="button button--primary" href="#/build">Build a bowl</a>
      </section>

      <section aria-labelledby="counter-heading" className="menu-block">
        <div className="section__title">
          <Ornament />
          <BlurText id="counter-heading" text="Today’s salads" />
          <p className="muted">From a recent counter. It changes daily; follow <a href={CAFE.instagram}>{CAFE.instagramHandle}</a> for today&rsquo;s.</p>
        </div>
        <DietFilter value={diet} onChange={choose} />
        <p className="results" aria-live="polite">{salads.length} {salads.length === 1 ? 'salad' : 'salads'}{diet ? ` labelled ${DIETS[diet].toLowerCase()}` : ''} · (vg) vegan, (gf) gluten-free</p>
        <ul className="grid grid--3 counter">
          {salads.map((s) => (
            <li key={s.id}>
              <SpotlightCard as="div" className="salad-card">
                <span className="salad-card__swatch" style={{ background: s.colour }} aria-hidden="true" />
                <h3>{s.name}</h3>
                <DietTags diets={s.diet} />
              </SpotlightCard>
            </li>
          ))}
        </ul>
      </section>

      <div className="grid grid--2 menu-lists">
        <section aria-labelledby="extras-heading" className="card">
          <h2 id="extras-heading">Proteins and sides</h2>
          <ul className="price-list">
            {[...PROTEINS, ...SIDES].map((p) => (
              <li key={p.id}>
                <div><span className="price-list__name">{p.name}{p.popular ? <span className="pill">Popular</span> : null}</span><DietTags diets={p.diet} /></div>
                <span className="price">{money(p.price)}</span>
                <AddButton item={p} onAdded={onAdded} />
              </li>
            ))}
          </ul>
        </section>
        <section aria-labelledby="drinks-heading" className="card">
          <h2 id="drinks-heading">Teas and coffee</h2>
          <ul className="price-list">
            {DRINKS.map((d) => (
              <li key={d.id}>
                <div><span className="price-list__name">{d.name}</span></div>
                <span className="price">{money(d.price)}</span>
                <AddButton item={d} onAdded={onAdded} />
              </li>
            ))}
          </ul>
        </section>
      </div>
      <p role="status" className="added">{added ? <>{added} <a href="#/basket">View your order</a></> : null}</p>
      <AllergyNote />
    </div>
  )
}
