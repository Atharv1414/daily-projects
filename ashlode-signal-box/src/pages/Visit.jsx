import { useEffect, useMemo, useRef, useState } from 'react'
import { useRouter } from '../lib/router.jsx'
import { longDate, openDays, placesLeft, PLACES, PRICE, problems, reference, shortDate, TIMES, today } from '../visit/booking.js'

function Field({ id, label, hint, error, ...input }) {
  return (
    <div className={`field${error ? ' field--wrong' : ''}`}>
      <label htmlFor={id}>{label}</label>
      {hint && <p id={`${id}-hint`} className="field__hint">{hint}</p>}
      <input id={id} aria-invalid={Boolean(error)} aria-describedby={[hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ') || undefined} {...input} />
      {error && <p id={`${id}-error`} className="field__error">{error}</p>}
    </div>
  )
}

export default function Visit() {
  const { params, go } = useRouter()
  const [from] = useState(today)
  const days = useMemo(() => openDays(from, 8), [from])
  const date = days.includes(params.get('date')) ? params.get('date') : days[0]
  const time = TIMES.includes(params.get('time')) ? params.get('time') : ''
  const [form, setForm] = useState({ people: 2, name: '', email: '', youngest: '', easy: false })
  const [wrong, setWrong] = useState({})
  const [booked, setBooked] = useState(null)
  const summary = useRef(null)
  const done = useRef(null)

  const choose = (next) => {
    const q = new URLSearchParams({ date, ...(time && { time }), ...next })
    go(`/visit?${q}`, { replace: true })
  }
  const edit = (name) => (e) => setForm({ ...form, [name]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  useEffect(() => {
    if (Object.keys(wrong).length > 0) summary.current?.focus()
  }, [wrong])
  useEffect(() => {
    if (booked) done.current?.focus()
  }, [booked])

  const submit = (e) => {
    e.preventDefault()
    const request = { ...form, date, time }
    const found = problems(request, from)
    setWrong(found)
    if (Object.keys(found).length === 0) setBooked({ ...request, code: reference(request) })
  }

  if (booked) {
    return (
      <section className="page">
        <h1 ref={done} tabIndex={-1}>See you up the steps</h1>
        <div className="ticket">
          <p className="ticket__code">{booked.code}</p>
          <p><b>{longDate(booked.date)}, {booked.time}</b><br />{booked.people} {Number(booked.people) === 1 ? 'person' : 'people'} on the frame, £{booked.people * PRICE} to pay on the day</p>
          {booked.easy && <p>We will have the training frame ready at ground level.</p>}
        </div>
        <p>Come ten minutes early and wear flat shoes. Bring a cloth if you have one: nobody touches a polished lever with a bare hand. This is a demonstration, so no booking has really been made.</p>
        <p><button type="button" className="button" onClick={() => setBooked(null)}>Change it</button></p>
      </section>
    )
  }

  return (
    <section className="page page--split">
      <div>
        <h1>Book a turn on the frame</h1>
        <p className="lead">45 minutes with the levers, up to {PLACES} people at a time, £{PRICE} each. Weekends all year.</p>
        <dl className="facts">
          <div><dt>Getting up</dt><dd>Seventeen steps with a rail on both sides. There is a training frame at ground level with the same locking, so nobody misses out.</dd></div>
          <div><dt>Strength</dt><dd>The heaviest lever, number 1, works a signal 900 yards away. It is more about timing than muscle.</dd></div>
          <div><dt>Watching</dt><dd>Free. The kettle is usually on, and the armchair belongs to the cat.</dd></div>
          <div><dt>Finding us</dt><dd>By the level crossing on Quarry Lane. Park at the station and walk along the footpath, five minutes on the flat.</dd></div>
        </dl>
      </div>
      <form onSubmit={submit} noValidate>
        {Object.keys(wrong).length > 0 && (
          <div className="errors" ref={summary} tabIndex={-1} role="alert">
            <p><b>Danger. Not clear to proceed:</b></p>
            <ul>{Object.entries(wrong).map(([key, text]) => <li key={key}><a href={`#${key}`}>{text}</a></li>)}</ul>
          </div>
        )}
        <fieldset id="date" tabIndex={-1}>
          <legend>Day</legend>
          <div className="choices">
            {days.map((d) => (
              <label key={d} className="choice"><input type="radio" name="date" checked={d === date} onChange={() => choose({ date: d })} /><span>{shortDate(d)}</span></label>
            ))}
          </div>
        </fieldset>
        <fieldset id="time" tabIndex={-1} aria-describedby={wrong.time ? 'time-error' : undefined}>
          <legend>Time</legend>
          <div className="choices choices--times">
            {TIMES.map((t) => {
              const left = placesLeft(date, t)
              return (
                <label key={t} className="choice">
                  <input type="radio" name="time" checked={t === time} disabled={left === 0} onChange={() => choose({ time: t })} />
                  <span>{t}<small>{left === 0 ? 'full' : `${left} left`}</small></span>
                </label>
              )
            })}
          </div>
          {wrong.time && <p id="time-error" className="field__error">{wrong.time}</p>}
        </fieldset>
        <div className="field">
          <label htmlFor="people">People pulling levers</label>
          <select id="people" value={form.people} onChange={edit('people')}>{[1, 2, 3, 4].map((n) => <option key={n}>{n}</option>)}</select>
        </div>
        <Field id="youngest" label="Age of the youngest" hint="Ten or over." inputMode="numeric" value={form.youngest} onChange={edit('youngest')} error={wrong.youngest} />
        <Field id="name" label="Name" autoComplete="name" value={form.name} onChange={edit('name')} error={wrong.name} />
        <Field id="email" label="Email" type="email" autoComplete="email" value={form.email} onChange={edit('email')} error={wrong.email} />
        <label className="tick"><input type="checkbox" checked={form.easy} onChange={edit('easy')} /> We would like the frame at ground level</label>
        <p><button type="submit" className="button button--solid">Book for £{form.people * PRICE}</button></p>
      </form>
    </section>
  )
}
