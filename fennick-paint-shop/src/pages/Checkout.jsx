import { useEffect, useRef, useState } from 'react'
import { useBasket } from '../components/Basket.jsx'
import { totals } from '../lib/basket.js'
import { money } from '../lib/catalogue.js'
import { DELIVERY, deliveryCost, deliveryOptions, isRemote, nextDayArrival, normalisePostcode, orderReference, REMOTE_SURCHARGE, validateCheckout } from '../lib/checkout.js'
import { describe } from './Basket.jsx'

const LABELS = { name: 'Full name', email: 'Email', phone: 'Phone (optional)', line1: 'Address line 1', town: 'Town or city', postcode: 'Postcode', delivery: 'Delivery', basket: 'Basket' }

export default function Checkout() {
  const { lines, dispatch } = useBasket()
  const options = deliveryOptions(lines)
  const [form, setForm] = useState({ name: '', email: '', phone: '', line1: '', town: '', postcode: '', delivery: options[0] ?? '' })
  const [errors, setErrors] = useState({})
  const [done, setDone] = useState(null)
  const [failedAttempts, setFailedAttempts] = useState(0)
  const summary = useRef(null)
  // Move focus to the error summary straight after a failed submit renders it (not later, mid-typing).
  useEffect(() => {
    if (failedAttempts) summary.current?.focus()
  }, [failedAttempts])
  const postcode = normalisePostcode(form.postcode)
  const delivery = options.includes(form.delivery) ? form.delivery : options[0]
  const sums = totals(lines, delivery, postcode)

  if (done) {
    return (
      <section className="page narrow confirmation">
        <p className="eyebrow">Order placed (demo)</p>
        <h1>Thank you, {done.name.split(' ')[0]}</h1>
        <p className="lede">Your reference is <strong>{done.ref}</strong>. {done.arrival}</p>
        <p>This is a portfolio site, so nothing was charged and nothing was sent: no email will arrive. Your basket has been emptied.</p>
        <p><a className="button" href="#/colours">Back to the colour card</a></p>
      </section>
    )
  }
  if (!lines.length) {
    return (
      <section className="page narrow">
        <h1>Checkout</h1>
        <p className="lede">There is nothing in your basket yet.</p>
        <p><a className="button" href="#/colours">Browse the colour card</a></p>
      </section>
    )
  }

  const update = (key) => (e) => setForm({ ...form, [key]: e.target.value })
  const submit = (e) => {
    e.preventDefault()
    const result = validateCheckout({ ...form, delivery }, lines)
    if (!result.ok) {
      setErrors(result.errors)
      setFailedAttempts((n) => n + 1)
      return
    }
    const ref = orderReference(lines, Date.now())
    const arrival = result.order.delivery === 'nextDay'
      ? `It should arrive on ${new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' }).format(new Date(`${nextDayArrival(new Date())}T12:00:00Z`))}.`
      : `${DELIVERY[result.order.delivery].note.split('.')[0]}.`
    dispatch({ type: 'clear' })
    setDone({ ref, name: result.order.name, arrival })
  }
  const field = (key, props = {}) => (
    <div className={`field ${errors[key] ? 'field--error' : ''}`}>
      <label htmlFor={`co-${key}`}>{LABELS[key]}</label>
      {errors[key] && <p className="field__error" id={`co-${key}-error`}>{errors[key]}</p>}
      <input id={`co-${key}`} value={form[key]} onChange={update(key)} aria-invalid={errors[key] ? 'true' : undefined}
        aria-describedby={errors[key] ? `co-${key}-error` : undefined} {...props} />
    </div>
  )

  return (
    <section className="page checkout">
      <h1>Checkout</h1>
      <p className="lede">A demonstration checkout: we check what you type, but nothing is charged or sent.</p>
      <div className="checkout__layout">
        <form onSubmit={submit} noValidate aria-label="Delivery details">
          {Object.keys(errors).length > 0 && (
            <div className="error-summary" role="alert" tabIndex={-1} ref={summary}>
              <h2>There is a problem</h2>
              <ul>{Object.entries(errors).map(([key, message]) => <li key={key}><a href={`#co-${key}`} onClick={(e) => { e.preventDefault(); document.getElementById(`co-${key}`)?.focus() }}>{message}</a></li>)}</ul>
            </div>
          )}
          {field('name', { autoComplete: 'name' })}
          {field('email', { type: 'email', autoComplete: 'email', inputMode: 'email' })}
          {field('phone', { type: 'tel', autoComplete: 'tel' })}
          {field('line1', { autoComplete: 'address-line1' })}
          {field('town', { autoComplete: 'address-level2' })}
          {field('postcode', { autoComplete: 'postal-code', className: 'input--short' })}
          <fieldset className={`field ${errors.delivery ? 'field--error' : ''}`} id="co-delivery" tabIndex={-1}>
            <legend>Delivery</legend>
            {options.map((id) => (
              <label key={id} className="option">
                <input type="radio" name="delivery" value={id} checked={delivery === id} onChange={update('delivery')} />
                <span>
                  <strong>{DELIVERY[id].label}</strong>, {money(deliveryCost(id, sums.subtotal, postcode))}
                  <span className="muted"> {DELIVERY[id].note}</span>
                </span>
              </label>
            ))}
            {postcode && isRemote(postcode) && <p className="muted">Courier deliveries to {postcode} cost {money(REMOTE_SURCHARGE)} more (Highlands and Islands, Northern Ireland and the Isles of Scilly).</p>}
          </fieldset>
          <button type="submit" className="button">Place order (demo)</button>
        </form>
        <aside className="summary" aria-labelledby="order-title">
          <h2 id="order-title">Your order</h2>
          <ul className="summary__lines">
            {lines.map((l) => {
              const { title, size } = describe(l)
              return <li key={l.key}><span>{l.qty} × {title}, {size}</span><span>{money(l.price * l.qty)}</span></li>
            })}
          </ul>
          <dl>
            <div><dt>Subtotal</dt><dd>{money(sums.subtotal)}</dd></div>
            <div><dt>Delivery</dt><dd>{money(sums.shipping)}</dd></div>
            <div className="summary__total"><dt>Total</dt><dd>{money(sums.total)}</dd></div>
            <div><dt>Includes VAT</dt><dd>{money(sums.vat)}</dd></div>
          </dl>
        </aside>
      </div>
    </section>
  )
}
