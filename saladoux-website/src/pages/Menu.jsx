import { Platter } from '../art/Dishes.jsx'
import { Allergens, DietFilter, DietTags } from '../components/Diet.jsx'
import { DIETS } from '../lib/cafe.js'
import { ofKind, suits } from '../lib/menu.js'
import { money } from '../lib/money.js'
import { Link, useRouter } from '../router.jsx'
import { useShop } from '../shop.jsx'

export default function Menu() {
  const { menu, live } = useShop()
  const { query, go } = useRouter()
  const diet = DIETS[query.diet] ? query.diet : ''
  const salads = ofKind(menu, 'salad').filter((s) => suits(s, diet))
  const priced = [['Bowls', 'size'], ['Add to a bowl', 'topping'], ['On the side', 'extra']]
  return (
    <div className="wrap page">
      <header className="page__head">
        <h1 tabIndex={-1}>Menu</h1>
        <p>The counter changes from day to day. {live ? 'This is what’s on it now.' : 'This one is from a recent post.'}</p>
      </header>
      <div className="menu">
        <section aria-labelledby="salads">
          <div className="menu__bar">
            <h2 id="salads">Salads</h2>
            <DietFilter value={diet} onChange={(d) => go(d ? `/menu?diet=${d}` : '/menu', { replace: true })} />
          </div>
          <ul className="menu__salads">
            {salads.map((s) => (
              <li key={s.id} className={s.status === 'sold-out' ? 'is-out' : undefined}>
                <Platter id={s.id} />
                <div>
                  <h3>{s.name} <DietTags diet={s.diet} /></h3>
                  {s.status === 'sold-out' ? <p className="out">Sold out today</p> : null}
                  <Allergens list={s.allergens} />
                </div>
              </li>
            ))}
          </ul>
          {salads.length ? null : <p>No salads with that label today.</p>}
        </section>
        <aside className="menu__prices">
          {priced.map(([title, kind]) => (
            <section key={kind} aria-label={title}>
              <h2>{title}</h2>
              <dl className="prices">
                {ofKind(menu, kind).map((i) => (
                  <div key={i.id}>
                    <dt>{i.name} {kind === 'size' ? <span className="muted">{i.salads} salads</span> : <DietTags diet={i.diet} />}{kind === 'size' ? null : <Allergens list={i.allergens} />}</dt>
                    <dd>{i.status === 'sold-out' ? 'Sold out' : money(i.price)}</dd>
                  </div>
                ))}
              </dl>
            </section>
          ))}
          <p><Link className="button button--wide" to="/order">Build a bowl</Link></p>
          <p className="small">Have an allergy? Tell us before you order. Everything is made in one small kitchen.</p>
        </aside>
      </div>
    </div>
  )
}
