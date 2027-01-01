import { useEffect, useRef, useState } from 'react'
import { ADULT, JUNIOR, longDate, price, problems, reference, sessions, shortDate, today, WAYS } from '../club/sessions.js'
import { useRouter } from '../lib/router.jsx'

const ORDER = ['date', 'adults', 'way', 'name', 'email']
const Problem = ({ id, text }) => (text ? <p className="problem" id={`${id}-problem`}>{text}</p> : null)

export default function Try() {
  const { params, go } = useRouter()
  const from = today()
  const list = sessions(from, 8)
  const [form, setForm] = useState({ adults: '1', juniors: '0', way: '', name: '', email: '' })
  const [found, setFound] = useState({})
  const [booked, setBooked] = useState(null)
  const alert = useRef(null)
  const thanks = useRef(null)
  const date = params.get('date') ?? ''
  const whole = { ...form, date }
  const count = ORDER.filter((k) => found[k]).length

  useEffect(() => { if (count > 0) alert.current?.focus() }, [found, count])
  useEffect(() => { if (booked) thanks.current?.focus() }, [booked])

  const set = (key) => (e) => {
    setForm({ ...form, [key]: e.target.value })
    setFound((f) => ({ ...f, [key]: undefined }))
  }
  const describe = (key) => ({ 'aria-invalid': found[key] ? true : undefined, 'aria-describedby': found[key] ? `${key}-problem` : undefined })
  const submit = (e) => {
    e.preventDefault()
    const wrong = problems(whole, from)
    setFound(wrong)
    if (Object.keys(wrong).length === 0) setBooked({ ...whole, code: reference(whole), cost: price(whole) })
  }

  if (booked) {
    return (
      <div className="try">
        <div className="ticket">
          <h1 ref={thanks} tabIndex={-1}>See you on the ice</h1>
          <p className="lead">{longDate(booked.date)} at {list.find((s) => s.date === booked.date)?.time}. Your reference is <strong>{booked.code}</strong>.</p>
          <p>Come fifteen minutes early to borrow shoes. Wear something stretchy and warm. Pay £{booked.cost} when you arrive.</p>
          <p>This is a demonstration, so no place has really been booked.</p>
          <button type="button" className="button" onClick={() => { setBooked(null); setForm({ ...form, way: '', name: '', email: '' }) }}>Book for somebody else</button>
        </div>
      </div>
    )
  }

  return (
    <div className="try">
      <div className="try__intro">
        <h1>Come and try</h1>
        <p className="lead">Two hours with a coach. £{ADULT}, or £{JUNIOR} for ages 8 to 17. Shoes, brushes and stones are all here.</p>
        <p>Carers come free: just bring them. The club is on one level, with a hoist in the changing room.</p>
      </div>
      <form noValidate onSubmit={submit}>
        {count > 0 && (
          <div className="alert" role="alert" tabIndex={-1} ref={alert}>
            <p><strong>{count === 1 ? 'One thing needs' : `${count} things need`} another look</strong></p>
            <ul>{ORDER.filter((k) => found[k]).map((k) => <li key={k}><a href={`#${k}`} onClick={(e) => { e.preventDefault(); document.getElementById(k)?.focus() }}>{found[k]}</a></li>)}</ul>
          </div>
        )}
        <fieldset id="date" tabIndex={-1} className="sessions" {...(found.date ? { 'aria-describedby': 'date-problem' } : {})}>
          <legend>Which session?</legend>
          <Problem id="date" text={found.date} />
          <div className="sessions__list">
            {list.map((s) => (
              <label key={s.date} className="session">
                <input type="radio" name="date" value={s.date} checked={date === s.date} disabled={s.left === 0} onChange={() => { go(`/try?date=${s.date}`, { replace: true }); setFound((f) => ({ ...f, date: undefined })) }} />
                <span><strong>{shortDate(s.date)}</strong> {s.time}<small>{s.left === 0 ? 'Full' : `${s.left} left`}</small></span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="row">
          <label>Adults<select id="adults" value={form.adults} onChange={set('adults')} {...describe('adults')}>{Array.from({ length: 9 }, (_, n) => <option key={n}>{n}</option>)}</select></label>
          <label>Aged 8 to 17<select value={form.juniors} onChange={set('juniors')}>{Array.from({ length: 9 }, (_, n) => <option key={n}>{n}</option>)}</select></label>
          <p className="row__price" aria-live="polite">£{price(form)}</p>
        </div>
        <Problem id="adults" text={found.adults} />
        <fieldset id="way" tabIndex={-1} className="ways" {...(found.way ? { 'aria-describedby': 'way-problem' } : {})}>
          <legend>How would you like to throw?</legend>
          <Problem id="way" text={found.way} />
          {WAYS.map(([id, name, text]) => (
            <label key={id} className="way"><input type="radio" name="way" value={id} checked={form.way === id} onChange={set('way')} /><span><strong>{name}</strong>{text}</span></label>
          ))}
        </fieldset>
        <label>Name<input id="name" autoComplete="name" value={form.name} onChange={set('name')} {...describe('name')} /></label>
        <Problem id="name" text={found.name} />
        <label>Email<input id="email" type="email" autoComplete="email" value={form.email} onChange={set('email')} {...describe('email')} /></label>
        <Problem id="email" text={found.email} />
        <button type="submit" className="button button--solid">Book for £{price(form)}</button>
      </form>
    </div>
  )
}
