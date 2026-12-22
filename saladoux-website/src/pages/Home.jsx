import { useRef } from 'react'
import { Bowl, Platter } from '../art/Dishes.jsx'
import { DietTags } from '../components/Diet.jsx'
import { Hours, OpenStatus } from '../components/Hours.jsx'
import { CAFE } from '../lib/cafe.js'
import { inSentence, londonParts } from '../lib/hours.js'
import { isOn, ofKind } from '../lib/menu.js'
import { money } from '../lib/money.js'
import { firstSlot, sayTime } from '../lib/slots.js'
import { Link } from '../router.jsx'
import { useShop } from '../shop.jsx'
import { DIRECTIONS } from './Visit.jsx'

/** Every salad being served, in a row you can slide along like the real counter. */
function Counter({ salads }) {
  const row = useRef(null)
  const slide = (way) => row.current.scrollBy({ left: way * row.current.clientWidth * 0.7, behavior: 'smooth' })
  return (
    <section className="counter" aria-labelledby="counter-heading">
      <div className="counter__head">
        <h2 id="counter-heading">On the counter</h2>
        <div className="counter__arrows">
          <button type="button" onClick={() => slide(-1)} aria-label="Back along the counter">←</button>
          <button type="button" onClick={() => slide(1)} aria-label="Further along the counter">→</button>
        </div>
      </div>
      <ul className="counter__row" ref={row}>
        {salads.map((s) => (
          <li key={s.id}>
            <Link to={`/order?add=${s.id}`} className="dish">
              <Platter id={s.id} />
              <span className="ticket">{s.name} <DietTags diet={s.diet} /></span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function Home() {
  const { menu, days, now, paused } = useShop()
  const salads = ofKind(menu, 'salad').filter(isOn)
  const sizes = ofKind(menu, 'size')
  const extras = [...ofKind(menu, 'topping'), ...ofKind(menu, 'extra')]
  const next = firstSlot(days)
  const today = londonParts(now).date
  const times = next ? days.find((d) => d.date === next.date).times.filter((t) => t.left > 0).slice(0, 6) : []
  return (
    <>
      <section className="hero">
        <h1 tabIndex={-1}>We’ll do the&nbsp;veg.</h1>
        <div className="hero__side">
          <p>Mediterranean salads, made at {CAFE.street}, {CAFE.town}. Fill a bowl with two, three or five of them, to eat in or take away.</p>
          <p className="actions">
            <Link className="button" to="/order">Build a bowl</Link>
            <Link className="button button--quiet" to="/menu">See the menu</Link>
          </p>
          <OpenStatus />
        </div>
      </section>
      <Counter salads={salads} />

      <section className="sizes wrap" aria-labelledby="sizes-heading">
        <h2 id="sizes-heading" className="big">Two, three or five&nbsp;salads</h2>
        <ul className="sizes__row">
          {sizes.map((s) => (
            <li key={s.id} style={{ '--salads': s.salads }}>
              <Link to={`/order?size=${s.id}`} className="size">
                <Bowl size={s.salads} salads={salads.slice(0, s.salads).map((x) => x.id)} />
                <span className="size__name">{s.name}</span>
                <span className="size__meta">{s.salads} salads, {money(s.price)}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section className="extras" aria-labelledby="extras-heading">
        <div className="wrap extras__inner">
          <div>
            <h2 id="extras-heading" className="big">Go on, add something</h2>
            <dl className="prices">
              {extras.map((e) => <div key={e.id}><dt>{e.name} <DietTags diet={e.diet} /></dt><dd>{money(e.price)}</dd></div>)}
            </dl>
          </div>
          <Platter id="harissa-chicken" className="extras__art" />
        </div>
      </section>

      <section className="ahead wrap" aria-labelledby="ahead-heading">
        <div>
          <h2 id="ahead-heading" className="big">Order ahead, skip the&nbsp;queue</h2>
          <p>Build your bowl, choose a time and pay online. It’ll be on the counter with your name on it.</p>
        </div>
        {next && !paused ? (
          <div>
            <h3>Collect {inSentence(next.date, today)}</h3>
            <ul className="times">{times.map((t) => <li key={t.time}><Link className="time" to={`/order?date=${next.date}&time=${t.time}`}>{sayTime(t.time)}</Link></li>)}</ul>
          </div>
        ) : null}
      </section>

      <section className="where" aria-labelledby="where-heading">
        <div className="wrap where__inner">
          <div>
            <h2 id="where-heading" className="big">{CAFE.street}, {CAFE.town}</h2>
            <p>A few minutes’ walk from the High Street and the bus station. There are a few tables inside, and everything can be taken away.</p>
            <p className="actions"><a className="button" href={DIRECTIONS}>Get directions</a></p>
          </div>
          <Hours />
        </div>
      </section>
    </>
  )
}
