import { useEffect, useState } from 'react'
import { LIMITS } from '../lib/details.js'
import { longDate } from '../lib/hours.js'
import { SLOT_MINUTES } from '../lib/slots.js'

const CONTACT = [
  { id: 'phone', label: 'Phone', type: 'tel' },
  { id: 'email', label: 'Email', type: 'email', hint: 'Customers see this, and their replies to order emails come here.' },
  { id: 'legalName', label: 'Business name', hint: 'The registered company, or the owner’s full name if there isn’t one.' },
  { id: 'companyNumber', label: 'Company number', hint: 'Leave empty if it isn’t a company.' },
  { id: 'registeredOffice', label: 'Registered office', hint: 'The address on Companies House. Leave empty if it isn’t a company.' },
  { id: 'vatNumber', label: 'VAT number', hint: 'Leave empty if you’re not registered.' },
]
const LIMIT_FIELDS = [
  { id: 'bowlsPerTime', label: `Bowls you can make every ${SLOT_MINUTES} minutes`, hint: 'When a collection time has this many, customers have to choose another.' },
  { id: 'noticeMinutes', label: 'Minutes of notice you need', hint: 'The kitchen screen also reminds you this long before an order is due.' },
  { id: 'daysAhead', label: 'Days ahead people can order', hint: '0 means today only.' },
]

/** One group of details with its own Save button, so a slip in one does not hold up another. */
function Group({ title, intro, fields, details, onSave }) {
  const [values, setValues] = useState(() => Object.fromEntries(fields.map((f) => [f.id, String(details[f.id])])))
  const [errors, setErrors] = useState({})
  const [saved, setSaved] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    setErrors({})
    const body = Object.fromEntries(Object.entries(values).map(([k, v]) => [k, LIMITS[k] ? (v.trim() === '' ? null : Number(v)) : v]))
    setSaved(await onSave(body, setErrors))
  }
  return (
    <section aria-labelledby={`group-${fields[0].id}`}>
      <h2 id={`group-${fields[0].id}`}>{title}</h2>
      <form className="group" onSubmit={submit} noValidate>
        {intro ? <p>{intro}</p> : null}
        {fields.map(({ id, label, hint, type = 'text' }) => (
          <div key={id} className="group__field">
            <label htmlFor={id}>{label}</label>
            {hint ? <p id={`${id}-hint`}>{hint}</p> : null}
            <input
              id={id} type={type} inputMode={LIMITS[id] ? 'numeric' : undefined} value={values[id]}
              aria-invalid={errors[id] ? true : undefined}
              aria-describedby={[hint ? `${id}-hint` : '', errors[id] ? `${id}-error` : ''].filter(Boolean).join(' ') || undefined}
              onChange={(e) => { setValues({ ...values, [id]: e.target.value }); setSaved(false) }}
            />
            {errors[id] ? <p id={`${id}-error`} className="bad">{errors[id]}</p> : null}
          </div>
        ))}
        <p className="group__save"><button type="submit" className="act">Save</button> <span role="status">{saved ? 'Saved' : ''}</span></p>
      </form>
    </section>
  )
}

function Closures({ details, waiting, today, onSave }) {
  const [next, setNext] = useState({ from: '', to: '', reason: '' })
  const [error, setError] = useState('')
  const closures = details.closures.filter((c) => c.to >= today)
  const save = (list) => {
    setError('')
    return onSave({ closures: list }, (fields) => setError(fields.closures))
  }
  const add = async (e) => {
    e.preventDefault()
    if (await save([...closures, { ...next, to: next.to || next.from }])) setNext({ from: '', to: '', reason: '' })
  }
  const input = (id) => ({ id: `closed-${id}`, value: next[id], onChange: (e) => setNext({ ...next, [id]: e.target.value }) })
  return (
    <section aria-labelledby="closures">
      <h2 id="closures">Days you’re closed</h2>
      <div className="group">
        <p>Holidays and one-off days, as well as your usual Sunday and Monday. Customers see these, and can’t order for them.</p>
        <ul className="closed">
          {closures.map((c) => {
            const orders = waiting.filter((w) => w.date >= c.from && w.date <= c.to).reduce((n, w) => n + w.count, 0)
            return (
              <li key={`${c.from} ${c.to}`}>
                <div>
                  <b>{longDate(c.from)}{c.to === c.from ? '' : ` to ${longDate(c.to)}`}</b> {c.reason}
                  {orders ? <p className="bad">{orders === 1 ? 'One order is' : `${orders} orders are`} already in for then. Call them, or cancel them on the Orders tab.</p> : null}
                </div>
                <button type="button" className="act act--quiet" onClick={() => save(closures.filter((x) => x !== c))}>Remove<span className="sr-only"> {longDate(c.from)}</span></button>
              </li>
            )
          })}
          {closures.length ? null : <li>None coming up.</li>}
        </ul>
        {details.closuresConfirmed ? null : <p><button type="button" className="act" onClick={() => save(closures)}>{closures.length ? 'These dates are right' : 'We’ve none planned'}</button></p>}
        <form className="closed__add" onSubmit={add} noValidate>
          <div><label htmlFor="closed-from">First day</label><input type="date" min={today} {...input('from')} /></div>
          <div><label htmlFor="closed-to">Last day</label><input type="date" min={next.from || today} {...input('to')} /></div>
          <div className="closed__reason"><label htmlFor="closed-reason">Why</label><input maxLength={60} placeholder="Summer holiday" {...input('reason')} /></div>
          <button type="submit" className="act act--quiet">Add</button>
        </form>
        <p role="alert" className="bad">{error}</p>
      </div>
    </section>
  )
}

/** Everything about the café that can change without a programmer, and what is left before the site can go live. */
export default function Cafe({ call, onTab }) {
  const [cafe, setCafe] = useState(null)
  useEffect(() => { call('/cafe').then((c) => c && setCafe(c)) }, [call])
  if (!cafe) return <p>Loading…</p>
  const { live, today, details, checks, waiting } = cafe
  const save = async (body, onFields) => {
    const latest = await call('/cafe', { method: 'PATCH', body, onFields })
    if (latest) setCafe(latest)
    return Boolean(latest)
  }
  const left = checks.filter((c) => !c.done)
  return (
    <>
      {live ? null : (
        <section aria-labelledby="launch">
          <h2 id="launch">{left.length ? `${left.length} of ${checks.length} left before the site can go live` : 'Ready to go live'}</h2>
          <ul className="todo">
            {checks.map((c) => (
              <li key={c.id} className={c.done ? 'todo__done' : undefined}>
                <h3>{c.label} <span>{c.done ? 'Done' : 'To do'}</span></h3>
                {c.done ? null : <p>{c.detail}{c.tab ? '' : ' This is set up with the website’s hosting, not here.'}</p>}
                {!c.done && c.tab === 'counter' ? <button type="button" className="act act--quiet" onClick={() => onTab('counter')}>Go to Counter</button> : null}
              </li>
            ))}
          </ul>
        </section>
      )}
      <Group title="Your details" fields={CONTACT} details={details} onSave={save} intro={live ? '' : 'Customers see these once the site is live. Until then the demo keeps showing its made-up phone number.'} />
      <Group title="How much you can take" fields={LIMIT_FIELDS} details={details} onSave={save} />
      <Closures details={details} waiting={waiting} today={today} onSave={save} />
      <section aria-labelledby="terms">
        <h2 id="terms">Ordering terms and privacy notice</h2>
        <div className="group">
          <p>Read <a href="/policies" target="_blank" rel="noreferrer">the page customers see</a>. It says how refunds work, what happens to people’s details and what you promise them. If it isn’t what you’d do, ask for it to be changed first.</p>
          {details.policiesAgreed ? <p><b>You agreed to these on {longDate(details.policiesAgreed)}.</b></p> : <p><button type="button" className="act" onClick={() => save({ policiesAgreed: true })}>We’ve read them and agree</button></p>}
        </div>
      </section>
    </>
  )
}
