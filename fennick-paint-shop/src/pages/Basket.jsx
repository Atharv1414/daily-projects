import { useBasket } from '../components/Basket.jsx'
import { MAX_QTY, totals } from '../lib/basket.js'
import { colourBySlug, finishById, litresLabel, money } from '../lib/catalogue.js'
import { FREE_DELIVERY_FROM } from '../lib/checkout.js'

export function describe(line) {
  const colour = colourBySlug(line.slug)
  const finish = line.finishId === 'tester' ? 'Tester pot' : finishById(line.finishId).name
  return { colour, title: `${colour.name}, ${finish}`, size: litresLabel(line.litres) }
}

export default function Basket() {
  const { lines, dispatch } = useBasket()
  const { subtotal, items } = totals(lines)
  const toFree = Math.max(0, FREE_DELIVERY_FROM - subtotal)
  const testersOnly = lines.length > 0 && lines.every((l) => l.finishId === 'tester')
  if (!lines.length) {
    return (
      <section className="page narrow">
        <h1>Your basket is empty</h1>
        <p className="lede">Start with a tester pot or two: they come through the letterbox.</p>
        <p><a className="button" href="#/colours">Browse the colour card</a></p>
      </section>
    )
  }
  return (
    <section className="page basket">
      <h1>Your basket</h1>
      <div className="basket__layout">
        <ul className="basket__lines" aria-label={`${items} items`}>
          {lines.map((line) => {
            const { colour, title, size } = describe(line)
            return (
              <li key={line.key} className="line">
                <span className="line__swatch" style={{ background: colour.hex }} aria-hidden="true" />
                <div className="line__what">
                  <a href={`#/colour/${colour.slug}`}>{title}</a>
                  <span className="muted">{size} · {money(line.price)} each</span>
                </div>
                <div className="line__qty">
                  <button type="button" className="stepper" aria-label={`One fewer ${title}`} onClick={() => dispatch({ type: 'setQty', key: line.key, qty: line.qty - 1 })}>−</button>
                  <label className="visually-hidden" htmlFor={`qty-${line.key}`}>Quantity of {title} {size}</label>
                  <input id={`qty-${line.key}`} type="number" min="0" max={MAX_QTY} inputMode="numeric" value={line.qty}
                    onChange={(e) => dispatch({ type: 'setQty', key: line.key, qty: e.target.value })} />
                  <button type="button" className="stepper" aria-label={`One more ${title}`} disabled={line.qty >= MAX_QTY} onClick={() => dispatch({ type: 'setQty', key: line.key, qty: line.qty + 1 })}>+</button>
                </div>
                <strong className="line__total">{money(line.price * line.qty)}</strong>
                <button type="button" className="link-button" onClick={() => dispatch({ type: 'remove', key: line.key })}>Remove<span className="visually-hidden"> {title} {size}</span></button>
              </li>
            )
          })}
        </ul>
        <aside className="summary" aria-labelledby="summary-title">
          <h2 id="summary-title">Summary</h2>
          <dl>
            <div><dt>Items</dt><dd>{items}</dd></div>
            <div><dt>Subtotal</dt><dd>{money(subtotal)}</dd></div>
          </dl>
          {testersOnly ? (
            <p className="muted">Testers only: they can come by letterbox post for £2.50.</p>
          ) : toFree > 0 ? (
            <>
              <p className="muted">Spend {money(toFree)} more for free standard delivery.</p>
              <progress max={FREE_DELIVERY_FROM} value={subtotal} aria-label="Progress towards free delivery" />
            </>
          ) : (
            <p className="good">Standard delivery is free.</p>
          )}
          <a className="button button--block" href="#/checkout">Go to checkout</a>
        </aside>
      </div>
    </section>
  )
}
