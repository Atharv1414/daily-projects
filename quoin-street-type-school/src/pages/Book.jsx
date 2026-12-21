import { useEffect, useRef, useState } from 'react'
import Field from '../components/Field.jsx'
import { COURSES, checkBooking, longDay, readBookings, saveBooking, sessions, ukToday } from '../lib/classes.js'

const ORDER = ['day', 'places', 'name', 'email', 'agree']

export default function Book({ query }) {
  const course = COURSES.find((c) => c.id === query.class)
  const [open] = useState(() => (course ? sessions(course, ukToday(), readBookings()).filter((s) => s.left > 0) : []))
  const [form, setForm] = useState(() => ({ day: open.some((s) => s.day === query.day) ? query.day : '', places: 1, name: '', email: '', needs: '', agree: false }))
  const [errors, setErrors] = useState({})
  const [tries, setTries] = useState(0)
  const [reference, setReference] = useState(null)
  const summary = useRef(null)
  const done = useRef(null)
  const count = Object.keys(errors).length

  useEffect(() => { if (tries) summary.current?.focus() }, [tries])
  useEffect(() => { if (reference) done.current?.focus() }, [reference])

  if (!course) {
    return (
      <div className="page-head">
        <h1 tabIndex={-1}>Which class?</h1>
        <p>That link does not name one of our classes. It may have finished.</p>
        <a className="button" href="#/classes">See the classes</a>
      </div>
    )
  }

  const unit = course.per ?? 'person'
  if (reference) {
    return (
      <div className="page-head">
        <h1 ref={done} tabIndex={-1}>That’s your apron</h1>
        <p>{form.name.trim()}, you have {form.places} {form.places === 1 ? 'place' : 'places'} on {course.name}, {longDay(form.day)}, {course.time}.</p>
        <p>Reference <b>{reference}</b>. A real school would now send a letter. This one is pretend, so nothing was sent or charged.</p>
        <a className="button" href="#/practice">Learn the case before you come</a>
      </div>
    )
  }

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.type === 'checkbox' ? e.target.checked : key === 'places' ? Number(e.target.value) : e.target.value })
  function submit(e) {
    e.preventDefault()
    const found = checkBooking(form, open.find((s) => s.day === form.day)?.left ?? course.places)
    setErrors(found)
    if (Object.keys(found).length) setTries(tries + 1)
    else setReference(saveBooking({ course: course.id, day: form.day, places: form.places }))
  }

  return (
    <div className="book">
      <header className="page-head">
        <h1 tabIndex={-1}>Book {course.name}</h1>
        <p>{course.line} {course.time[0].toUpperCase() + course.time.slice(1)}.</p>
      </header>
      <form onSubmit={submit} noValidate>
        {count > 0 && (
          <div className="summary" role="alert" tabIndex={-1} ref={summary}>
            <h2>{count === 1 ? 'One thing to put right' : `${count} things to put right`}</h2>
            <ul>{ORDER.filter((k) => errors[k]).map((k) => <li key={k}><a href={`#${k}`} onClick={(e) => { e.preventDefault(); document.getElementById(k).focus() }}>{errors[k]}</a></li>)}</ul>
          </div>
        )}
        <Field id="day" label="Date" error={errors.day}>
          {(props) => (
            <select {...props} value={form.day} onChange={set('day')}>
              <option value="">Choose a date</option>
              {open.map((s) => <option key={s.day} value={s.day}>{longDay(s.day)} ({s.left} left)</option>)}
            </select>
          )}
        </Field>
        <Field id="places" label={course.per ? 'Pairs' : 'Places'} error={errors.places}>
          {(props) => <select {...props} value={form.places} onChange={set('places')}>{[1, 2, 3, 4].map((n) => <option key={n}>{n}</option>)}</select>}
        </Field>
        <Field id="name" label="Your name" error={errors.name}>{(props) => <input {...props} value={form.name} autoComplete="name" onChange={set('name')} />}</Field>
        <Field id="email" label="Email" error={errors.email}>{(props) => <input {...props} type="email" value={form.email} autoComplete="email" onChange={set('email')} />}</Field>
        <Field id="needs" label="Anything we should set up for you? (optional)" hint="A lower bench, a stool, large-print notes, a quieter corner.">{(props) => <textarea {...props} rows="3" value={form.needs} onChange={set('needs')} />}</Field>
        <div className={errors.agree ? 'field field--error' : 'field'}>
          {errors.agree && <p className="field__error" id="agree-error">{errors.agree}</p>}
          <label className="tick"><input id="agree" type="checkbox" checked={form.agree} aria-describedby={errors.agree ? 'agree-error' : undefined} aria-invalid={errors.agree ? true : undefined} onChange={set('agree')} /> I will wear closed shoes. Type is lead, and it falls on toes.</label>
        </div>
        <p className="book__total">Total <b>£{course.price * form.places}</b> <span>£{course.price} a {unit}</span></p>
        <button className="button" type="submit">Book {form.places === 1 ? 'it' : `${form.places} ${course.per ? 'pairs' : 'places'}`}</button>
      </form>
    </div>
  )
}
