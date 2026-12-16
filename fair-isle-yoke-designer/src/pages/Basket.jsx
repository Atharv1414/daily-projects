import { useEffect, useRef, useState } from 'react'
import Ball from '../components/Ball.jsx'
import { empty, FREE_DELIVERY, linePence, MAX_BALLS, PATTERN_PENCE, removeKit, setBalls, totals, useBasket } from '../lib/basket.js'
import { checkOrder } from '../lib/checkout.js'
import { pounds, shade } from '../lib/yarn.js'

export default function Basket() {
  const items = useBasket()
  const [delivery, setDelivery] = useState('post')
  const [placed, setPlaced] = useState(null)
  const sums = totals(items, delivery)
  const done = useRef(null)

  useEffect(() => {
    if (placed) done.current?.focus()
  }, [placed])

  if (placed) {
    return (
      <div className="page">
        <h1 ref={done} tabIndex={-1}>That would be on its way</h1>
        <p className="lead">This shop is made up, so nothing was ordered, paid for or sent. Thank you for trying it.</p>
        <p>Your order came to {pounds(placed.total)}{placed.delivery === 'collect' ? ', to collect from the shed' : ''}.</p>
        <p><a className="button" href="#/design">Design another yoke</a></p>
      </div>
    )
  }
  if (items.length === 0) {
    return (
      <div className="page">
        <h1 tabIndex={-1}>Basket</h1>
        <p className="lead">Nothing here yet.</p>
        <p><a className="button" href="#/design">Design a yoke</a> <a className="button button--quiet" href="#/yarn">Buy loose balls</a></p>
      </div>
    )
  }
  return (
    <div className="page">
      <h1 tabIndex={-1}>Basket</h1>
      <div className="basket">
        <div>
          <ul className="basket__lines">
            {items.map((i) => (i.kit ? (
              <li key={i.kit}>
                <div className="basket__swatch" aria-hidden="true">{i.balls.map(([id, n]) => <span key={id} style={{ background: shade(id).hex, flexGrow: n }} />)}</div>
                <div className="basket__what">
                  <h2>{i.name}, kit and pattern</h2>
                  <p>{i.balls.map(([id, n]) => `${n} ${shade(id).name}`).join(', ')}. Pattern {pounds(PATTERN_PENCE)}.</p>
                  <p><a href={i.kit}>Open this design</a></p>
                </div>
                <p className="basket__price">{pounds(linePence(i))}</p>
                <button type="button" className="button button--quiet" aria-label={`Remove ${i.name} kit`} onClick={() => removeKit(i.kit)}>Remove</button>
              </li>
            ) : (
              <li key={i.shade}>
                <Ball hex={shade(i.shade).hex} />
                <div className="basket__what">
                  <h2>{shade(i.shade).name}</h2>
                  <label className="field field--inline"><span>Balls</span>
                    <select aria-label={`Balls of ${shade(i.shade).name}`} value={i.balls} onChange={(e) => setBalls(i.shade, Number(e.target.value))}>
                      {Array.from({ length: MAX_BALLS }, (_, n) => <option key={n + 1}>{n + 1}</option>)}
                    </select>
                  </label>
                </div>
                <p className="basket__price">{pounds(linePence(i))}</p>
                <button type="button" className="button button--quiet" aria-label={`Remove ${shade(i.shade).name}`} onClick={() => setBalls(i.shade, 0)}>Remove</button>
              </li>
            )))}
          </ul>
          <dl className="basket__sums">
            <div><dt>Goods</dt><dd>{pounds(sums.goods)}</dd></div>
            <div><dt>Delivery</dt><dd>{sums.post ? pounds(sums.post) : 'Free'}</dd></div>
            <div className="basket__total"><dt>Total</dt><dd>{pounds(sums.total)}</dd></div>
          </dl>
          {sums.post > 0 && <p className="hint">Spend {pounds(FREE_DELIVERY - sums.goods)} more for free delivery.</p>}
        </div>
        <Checkout delivery={delivery} setDelivery={setDelivery} onPlaced={() => { setPlaced({ ...sums, delivery }); empty() }} />
      </div>
    </div>
  )
}

function Checkout({ delivery, setDelivery, onPlaced }) {
  const [values, setValues] = useState({ name: '', email: '', postcode: '' })
  const [errors, setErrors] = useState([])
  const summary = useRef(null)
  const errorFor = (field) => errors.find((e) => e.field === field)?.text

  useEffect(() => {
    if (errors.length) summary.current?.focus()
  }, [errors])

  const input = (field, label, extra) => {
    const error = errorFor(field)
    return (
      <div className="field">
        <label htmlFor={field}>{label}</label>
        <input id={field} value={values[field]} aria-invalid={Boolean(error)} aria-describedby={error ? `${field}-error` : undefined} onChange={(e) => setValues({ ...values, [field]: e.target.value })} {...extra} />
        {error && <p className="error" id={`${field}-error`}>{error}</p>}
      </div>
    )
  }
  return (
    <form
      className="panel" noValidate aria-labelledby="checkout-title"
      onSubmit={(event) => {
        event.preventDefault()
        const found = checkOrder({ ...values, delivery })
        setErrors(found)
        if (!found.length) onPlaced()
      }}
    >
      <h2 id="checkout-title">Order (demo)</h2>
      {errors.length > 0 && (
        <div className="summary" role="alert" tabIndex={-1} ref={summary}>
          <h3>Check these details</h3>
          <ul>{errors.map((e) => <li key={e.field}><a href={`#${e.field}`} onClick={(event) => { event.preventDefault(); document.getElementById(e.field).focus() }}>{e.text}</a></li>)}</ul>
        </div>
      )}
      {input('name', 'Name', { autoComplete: 'off' })}
      {input('email', 'Email', { type: 'email', autoComplete: 'off' })}
      <fieldset className="choices">
        <legend>Delivery</legend>
        <label><input type="radio" name="delivery" checked={delivery === 'post'} onChange={() => setDelivery('post')} /> Post, {pounds(395)}, or free over {pounds(FREE_DELIVERY)}</label>
        <label><input type="radio" name="delivery" checked={delivery === 'collect'} onChange={() => setDelivery('collect')} /> Collect from the shed, free</label>
      </fieldset>
      {delivery === 'post' && input('postcode', 'Postcode', { autoComplete: 'off', className: 'input--short' })}
      <button type="submit" className="button">Place order (demo)</button>
      <p className="hint">No card is asked for and nothing is sent. Any made-up details will do.</p>
    </form>
  )
}
