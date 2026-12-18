import { useState } from 'react'
import Bowl from '../components/Bowl.jsx'
import Stepper from '../components/Stepper.jsx'
import { longDate, preorderMessage, totals, validateCheckout } from '../lib/basket.js'
import { money } from '../lib/money.js'
import { go } from '../lib/router.js'
import { pickupDays } from '../lib/slots.js'
import { dispatch, setLastOrder, useBasket } from '../lib/store.js'
import { shortDate } from './Plans.jsx'

const FIELDS = [
  ['name', 'Name', 'name', 'text'],
  ['phone', 'Phone', 'tel', 'tel'],
]

function Line({ line }) {
  return (
    <li className="line">
      <div className="line__art" aria-hidden="true">
        {line.kind === 'bowl' ? <Bowl salads={line.bowl.salads} /> : <span className="line__icon">{line.kind === 'plan' ? '7' : '•'}</span>}
      </div>
      <div className="line__body">
        <h3 className="line__name">{line.name}</h3>
        {line.detail ? <p className="line__meta">{line.kind === 'plan' ? `${line.weeks} weeks, first lunch ${shortDate(line.dates[0])}` : line.detail}</p> : null}
        <div className="line__actions">
          {line.kind !== 'plan' ? (
            <Stepper id={`qty-${line.key}`} label={`Quantity of ${line.name}`} value={line.qty} min={1} max={20} onChange={(qty) => dispatch({ type: 'setQty', key: line.key, qty })} />
          ) : null}
          <button type="button" className="link-button" onClick={() => dispatch({ type: 'remove', key: line.key })}>Remove{' '}<span className="sr-only">{line.name}</span></button>
        </div>
      </div>
      <p className="line__total">{money(line.total)}</p>
    </li>
  )
}

export default function Basket() {
  const basket = useBasket()
  const t = totals(basket)
  const [days] = useState(() => pickupDays())
  const [form, setForm] = useState({ name: '', phone: '', day: '', slot: '', notes: '' })
  const slots = days.find((d) => d.date === form.day)?.slots ?? []
  const [errors, setErrors] = useState({})

  if (t.lines.length === 0) {
    return (
      <div className="page page--narrow">
        <h1 tabIndex={-1}>Your order is empty</h1>
        <p>Saladoux takes pre-orders on WhatsApp. Build an order here and this site writes the message for you.</p>
        <p><a href="#/build">Build a bowl</a>, look at the <a href="#/menu">menu</a> or set up a <a href="#/lunch-plans">lunch plan</a>.</p>
      </div>
    )
  }

  const field = (k) => ({
    id: k,
    value: form[k],
    'aria-invalid': errors[k] ? true : undefined,
    'aria-describedby': errors[k] ? `${k}-error` : undefined,
    onChange: (e) => setForm((f) => ({ ...f, [k]: e.target.value })),
  })

  const submit = (e) => {
    e.preventDefault()
    const problems = validateCheckout(form, basket, days)
    setErrors(problems)
    if (Object.keys(problems).length) {
      requestAnimationFrame(() => document.getElementById('checkout-errors')?.focus())
      return
    }
    setLastOrder({ name: form.name.trim(), total: t.total, message: preorderMessage(form, basket) })
    dispatch({ type: 'clear' })
    go('/order')
  }

  return (
    <div className="page">
      <header className="page__head"><h1 tabIndex={-1}>Your order</h1></header>
      <div className="detail detail--basket">
        <section aria-labelledby="items-heading">
          <h2 id="items-heading" className="sr-only">Items</h2>
          <ul className="lines">{t.lines.map((l) => <Line key={l.key} line={l} />)}</ul>
          <p className="basket__more"><a href="#/build">Add another bowl</a> · <a href="#/menu">Add drinks or sides</a></p>
        </section>
        <form className="card checkout" onSubmit={submit} noValidate aria-labelledby="checkout-heading">
          <h2 id="checkout-heading">Pre-order details</h2>
          <p className="summary__total summary__rows"><span>Total</span><span>{money(t.total)}</span></p>
          {Object.keys(errors).length ? (
            <div id="checkout-errors" className="error-summary" role="alert" tabIndex={-1}>
              <h3>Please check</h3>
              <ul>{Object.entries(errors).map(([k, m]) => <li key={k}><a href={`#${k}`} onClick={(e) => { e.preventDefault(); document.getElementById(k)?.focus() }}>{m}</a></li>)}</ul>
            </div>
          ) : null}
          {t.needsSlot ? (
            days.length ? (
              <div className="pickup">
                <div className="field">
                  <label htmlFor="day">Collection day</label>
                  <select {...field('day')} onChange={(e) => setForm((f) => ({ ...f, day: e.target.value, slot: '' }))}>
                    <option value="">Choose a day</option>
                    {days.map((d) => <option key={d.date} value={d.date}>{d.today ? `Today, ${longDate(d.date)}` : longDate(d.date)}</option>)}
                  </select>
                  {errors.day ? <p id="day-error" className="field-error">{errors.day}</p> : null}
                </div>
                <div className="field">
                  <label htmlFor="slot">Time</label>
                  <select {...field('slot')} disabled={!form.day}>
                    <option value="">{form.day ? 'Choose a time' : 'Choose a day first'}</option>
                    {slots.map((s) => <option key={s} value={s}>{s}</option>)}
                  </select>
                  {errors.slot ? <p id="slot-error" className="field-error">{errors.slot}</p> : null}
                </div>
              </div>
            ) : (
              <p id="day" tabIndex={-1} className="notice">There are no collection times in the next week. Message Saladoux on WhatsApp instead.</p>
            )
          ) : null}
          {FIELDS.map(([k, label, auto, type]) => (
            <div key={k} className="field">
              <label htmlFor={k}>{label}</label>
              <input type={type} autoComplete={auto} {...field(k)} />
              {errors[k] ? <p id={`${k}-error`} className="field-error">{errors[k]}</p> : null}
            </div>
          ))}
          <div className="field">
            <label htmlFor="notes">Allergies or notes <span className="muted">(optional)</span></label>
            <textarea rows={3} maxLength={300} {...field('notes')} />
            {errors.notes ? <p id="notes-error" className="field-error">{errors.notes}</p> : null}
          </div>
          <p className="muted">Next, this site writes your WhatsApp message to Saladoux. You send it; pay when you collect.</p>
          <button type="submit" className="button button--primary button--wide">Write my WhatsApp pre-order · {money(t.total)}</button>
        </form>
      </div>
    </div>
  )
}
