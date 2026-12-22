import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { Bowl } from '../art/Dishes.jsx'
import { dispatch, setPaying, useOrder } from '../basket.js'
import { Allergens } from '../components/Diet.jsx'
import Stepper from '../components/Stepper.jsx'
import { savedContact, saveContact } from '../contact.js'
import { orderLoad, priceBasket } from '../lib/basket.js'
import { longDate, londonParts, relativeDate } from '../lib/hours.js'
import { isOn, ofKind } from '../lib/menu.js'
import { money } from '../lib/money.js'
import { checkoutProblems, NOTES_MAX } from '../lib/order.js'
import { firstSlot, sayTime } from '../lib/slots.js'
import { Link, useRouter } from '../router.jsx'
import { useShop } from '../shop.jsx'

const newRequestId = () => Array.from(window.crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('')

function Line({ line }) {
  return (
    <li className="line">
      {line.bowl ? <Bowl className="line__bowl" salads={line.bowl.salads} size={Math.max(1, line.bowl.salads.length)} toppings={line.bowl.toppings} /> : null}
      <div className="line__body">
        <h3>{line.name}</h3>
        {line.bowl ? <p className="small">{[...line.salads, ...line.toppings].join(', ')}</p> : null}
        {line.problem ? <p className="field__error">{line.problem}</p> : null}
        <Stepper label={line.name} value={line.qty} onChange={(qty) => dispatch({ type: 'setQty', key: line.key, qty })} />
      </div>
      <p className="line__total">{money(line.total)}</p>
    </li>
  )
}

function Field({ id, label, hint, error, children }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {hint ? <p id={`${id}-hint`} className="small">{hint}</p> : null}
      {children}
      {error ? <p id={`${id}-error`} className="field__error">{error}</p> : null}
    </div>
  )
}

export default function Checkout() {
  const { menu, days, now, paused, payments, cafe, refresh } = useShop()
  const { query, go } = useRouter()
  const { basket, paying } = useOrder()
  const priced = priceBasket(menu, basket.items)
  const load = orderLoad(priced)
  const [form, setForm] = useState({ date: query.date ?? '', time: query.time ?? '', name: '', email: '', phone: '', notes: '' })
  const [errors, setErrors] = useState({})
  const [failure, setFailure] = useState('')
  const [sending, setSending] = useState(false)
  const [cameBack, setCameBack] = useState(false)
  const requestId = useRef(null)

  useEffect(() => {
    setForm((f) => ({ ...f, ...Object.fromEntries(Object.entries(savedContact()).map(([k, v]) => [k, f[k] || v])) }))
    refresh()
  }, [refresh])

  // The browser's own back button can bring this page back exactly as it was left, mid-payment.
  useEffect(() => {
    const onShow = (e) => e.persisted && setSending(false)
    window.addEventListener('pageshow', onShow)
    return () => window.removeEventListener('pageshow', onShow)
  }, [])

  // Coming back from the payment page gives up the time we were holding.
  useEffect(() => {
    if (!query.back) return
    setCameBack(true)
    go('/checkout', { replace: true })
    api(`/orders/${encodeURIComponent(query.back)}/release`, { method: 'POST' })
      .then((order) => (order.status === 'expired' ? refresh() : go(`/order/${order.token}`, { replace: true })))
      .catch(() => {})
  }, [query.back, go, refresh])

  if (!priced.lines.length) {
    return (
      <div className="wrap page page--narrow">
        <h1 tabIndex={-1}>Nothing in your order yet</h1>
        <p>Pick a size, choose your salads and they’ll show up here.</p>
        <p className="actions"><Link className="button" to="/order">Build a bowl</Link><Link className="button button--quiet" to="/menu">See the menu</Link></p>
      </div>
    )
  }

  const today = londonParts(now).date
  const suggested = firstSlot(days, load)
  const day = days.find((d) => d.date === form.date) ?? days.find((d) => d.date === suggested?.date) ?? days[0]
  const set = (changes) => {
    setForm((f) => ({ ...f, ...changes }))
    setErrors((e) => Object.fromEntries(Object.entries(e).filter(([k]) => !(k in changes))))
  }
  const input = (id) => ({
    id,
    name: id,
    value: form[id],
    onChange: (e) => set({ [id]: e.target.value }),
    'aria-invalid': errors[id] ? true : undefined,
    'aria-describedby': [id === 'name' ? '' : `${id}-hint`, errors[id] ? `${id}-error` : ''].filter(Boolean).join(' ') || undefined,
  })
  const show = (fields, message = '') => {
    setErrors(fields)
    setFailure(message)
    const first = ['date', 'time', 'name', 'email', 'phone', 'notes'].find((k) => fields[k])
    requestAnimationFrame(() => (first ? document.getElementById(first === 'date' ? 'time' : first) : document.getElementById('failure'))?.focus())
  }

  const submit = async (e) => {
    e.preventDefault()
    if (sending) return
    const order = { ...form, date: day?.date ?? '' }
    const problems = checkoutProblems(order, days, load)
    if (Object.keys(problems).length) return show(problems)
    if (priced.problem) return show({}, priced.problem)
    setSending(true)
    setFailure('')
    saveContact(form)
    requestId.current ??= newRequestId()
    try {
      // If they left an earlier payment half done, let that time go. If it went through after all, show it instead of charging twice.
      if (paying) {
        const earlier = await api(`/orders/${encodeURIComponent(paying)}/release`, { method: 'POST' }).catch((error) => {
          if (error.status !== 404) throw error
        })
        if (earlier && !['expired', 'cancelled'].includes(earlier.status)) return go(`/order/${paying}`)
        setPaying(null)
      }
      const { token, url } = await api('/orders', { method: 'POST', body: { ...order, items: basket.items, total: priced.total, allergens: priced.allergens, requestId: requestId.current } })
      setPaying(token)
      if (url.startsWith('/')) go(url)
      else window.location.assign(url)
    } catch (error) {
      // After a dropped connection the same id is sent again, so the order cannot be made twice.
      if (!error.offline) requestId.current = null
      await refresh()
      setSending(false)
      show(error.fields ?? {}, error.fields ? '' : error.message)
    }
  }

  const inOrder = new Set(basket.items.map((i) => i.id))
  const offers = ofKind(menu, 'extra').filter((x) => isOn(x) && !inOrder.has(x.id))
  return (
    <form className="wrap page checkout" onSubmit={submit} noValidate>
      <div className="checkout__main">
        <header className="page__head"><h1 tabIndex={-1}>Your order</h1></header>
        {cameBack ? <p className="message" role="status">You haven’t paid, and nothing was charged. Your order is still here.</p> : null}

        <section aria-labelledby="what-heading">
          <h2 id="what-heading" className="sr-only">What you’re having</h2>
          <ul className="lines">{priced.lines.map((l) => <Line key={l.key} line={l} />)}</ul>
          {offers.length ? (
            <div className="offers">
              <h3 className="offers__title">Anything with that?</h3>
              <ul className="offers__row">
                {offers.map((x) => <li key={x.id}><button type="button" className="offer" onClick={() => dispatch({ type: 'addExtra', id: x.id })}><span className="sr-only">Add </span>{x.name} <span>{money(x.price)}</span></button></li>)}
              </ul>
            </div>
          ) : null}
          <p><Link to="/order">Add another bowl</Link></p>
        </section>

        <section aria-labelledby="when-heading">
          <h2 id="when-heading">When will you collect?</h2>
          {day ? (
            <>
              <fieldset className="chips chips--days">
                <legend className="sr-only">Day</legend>
                {days.map((d) => (
                  <label key={d.date} className="chip"><input type="radio" name="date" value={d.date} checked={d.date === day.date} onChange={() => set({ date: d.date, time: '' })} /><span>{relativeDate(d.date, today)}</span></label>
                ))}
              </fieldset>
              <fieldset id="time" tabIndex={-1} className="times" aria-describedby={errors.time || errors.date ? 'time-error' : undefined}>
                <legend className="sr-only">Time on {longDate(day.date)}</legend>
                {day.times.map((t) => {
                  const full = t.left < load
                  return (
                    <label key={t.time} className="time">
                      <input type="radio" name="time" value={t.time} checked={form.time === t.time} disabled={full} onChange={() => set({ date: day.date, time: t.time })} />
                      <span>{sayTime(t.time)}{full ? <small>Full</small> : null}</span>
                    </label>
                  )
                })}
              </fieldset>
              {errors.time || errors.date ? <p id="time-error" className="field__error">{errors.time ?? errors.date}</p> : null}
            </>
          ) : <p className="message">There are no collection times to choose at the moment. <Link to="/visit">See when we’re open</Link></p>}
        </section>

        <section aria-labelledby="who-heading">
          <h2 id="who-heading">Who’s it for?</h2>
          <Field id="name" label="Name" error={errors.name}><input autoComplete="name" {...input('name')} /></Field>
          <Field id="email" label="Email" hint="For your order confirmation." error={errors.email}><input type="email" autoComplete="email" {...input('email')} /></Field>
          <Field id="phone" label="Phone" hint="Only used if there’s a problem with your order." error={errors.phone}><input type="tel" autoComplete="tel" {...input('phone')} /></Field>
          <Field id="notes" label="Allergies or notes (optional)" hint={`Everything is made in one small kitchen, so traces of any allergen are possible. If yours is serious, call ${cafe.phone} before you order.`} error={errors.notes}><textarea rows={3} maxLength={NOTES_MAX} {...input('notes')} /></Field>
        </section>
      </div>

      <section className="summary summary--pay" aria-labelledby="pay-heading">
        <h2 id="pay-heading" className="summary__title">To pay</h2>
        <dl className="prices">
          {priced.lines.map((l) => <div key={l.key}><dt>{l.qty > 1 ? `${l.qty} × ` : ''}{l.name}</dt><dd>{money(l.total)}</dd></div>)}
          <div className="prices__total"><dt>Total</dt><dd>{money(priced.total)}</dd></div>
        </dl>
        <p>{form.time && day ? <>Collect <b>{relativeDate(day.date, today)}, {sayTime(form.time)}</b></> : 'Choose a time to collect'}</p>
        <Allergens list={priced.allergens} />
        <div id="failure" tabIndex={-1} role="alert">{failure ? <p className="message message--bad">{failure}</p> : null}</div>
        <button type="submit" className="button button--wide" disabled={sending || paused || !day}>{sending ? 'One moment…' : <>Pay <span>{money(priced.total)}</span></>}</button>
        <p className="small">{payments === 'live' ? 'You’ll pay by card on Stripe’s secure page.' : 'This is a demo, so no card is charged.'} By paying you agree to the <Link to="/policies">ordering terms</Link>.</p>
      </section>
    </form>
  )
}
