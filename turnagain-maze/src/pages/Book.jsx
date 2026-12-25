import { useRef, useState } from 'react'
import Level from '../components/Level.jsx'
import MazePlan from '../components/MazePlan.jsx'
import { Link, useRouter } from '../lib/router.jsx'
import { useNow } from '../lib/useNow.js'
import { mazeOn } from '../maze/day.js'
import { PRICES, pounds, priceFor, problemsWith, readBooking, referenceFor, size, slotsOn } from '../visit/booking.js'
import { bookable, closedReason, dayNumber, hoursOn, lastBookable, longDate, monthAfter, monthGrid, monthName, openDays } from '../visit/calendar.js'

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const PARTY = [
  ['adults', 'Adults', pounds(PRICES.adult)],
  ['children', 'Children, 4 to 15', pounds(PRICES.child)],
  ['under4', 'Under 4', 'Free'],
]
const FIELD_IDS = { date: 'day', time: 'time', party: 'party', name: 'name', email: 'email' }

export default function Book() {
  const { params, go } = useRouter()
  const now = useNow()
  const booking = readBooking(params, now)
  const [details, setDetails] = useState({ name: '', email: '' })
  const [problems, setProblems] = useState({})
  const [ticket, setTicket] = useState(null)
  const summary = useRef(null)

  const change = (next) => {
    const merged = { ...booking, ...next }
    if (next.date && next.date !== booking.date) merged.time = null
    const query = new URLSearchParams(Object.entries(merged).filter(([, value]) => value !== null))
    go(`/book?${query}`, { replace: true })
    setProblems({})
  }

  const submit = (event) => {
    event.preventDefault()
    const found = problemsWith(booking, details)
    setProblems(found)
    if (Object.keys(found).length > 0) {
      setTimeout(() => summary.current?.focus())
      return
    }
    setTicket({ ...booking, name: details.name.trim(), reference: referenceFor(booking, details.name) })
    window.scrollTo(0, 0)
  }

  if (ticket) return <Ticket ticket={ticket} onAgain={() => setTicket(null)} />

  const price = priceFor(booking)
  return (
    <form className="book" onSubmit={submit} noValidate>
      <header className="page-head">
        <h1>Pick your maze</h1>
        <p className="lead">Every day is a different walk. Midweek is gentlest, and Sundays are for people who like to suffer.</p>
      </header>
      {Object.keys(problems).length > 0 && (
        <div className="errors" role="alert" tabIndex={-1} ref={summary}>
          <h2>Something is missing</h2>
          <ul>{Object.entries(problems).map(([field, text]) => <li key={field}><a href={`#${FIELD_IDS[field]}`}>{text}</a></li>)}</ul>
        </div>
      )}

      <div className="book__form">
        <Calendar now={now} selected={booking.date} onSelect={(date) => change({ date })} />
        <Slots now={now} booking={booking} onSelect={(time) => change({ time })} />

        <fieldset id="party" tabIndex={-1}>
          <legend>Who is coming</legend>
          {PARTY.map(([key, name, each]) => (
            <div className="counter" key={key}>
              <span id={`${key}-name`}>{name} <small>{each}</small></span>
              <button type="button" aria-label={`One fewer: ${name}`} disabled={booking[key] === 0} onClick={() => change({ [key]: booking[key] - 1 })}>−</button>
              <output aria-labelledby={`${key}-name`}>{booking[key]}</output>
              <button type="button" aria-label={`One more: ${name}`} disabled={size(booking) >= 12} onClick={() => change({ [key]: booking[key] + 1 })}>+</button>
            </div>
          ))}
          {problems.party && <p className="problem">{problems.party}</p>}
        </fieldset>

        <fieldset>
          <legend>Your details</legend>
          <Field id="name" label="Name" autoComplete="name" problem={problems.name} value={details.name} onChange={(name) => setDetails({ ...details, name })} />
          <Field id="email" label="Email" type="email" autoComplete="email" problem={problems.email} value={details.email} onChange={(email) => setDetails({ ...details, email })} />
        </fieldset>
      </div>

      <aside className="book__sum" aria-label="Your booking">
        {booking.date ? (
          <>
            <MazePlan maze={mazeOn(booking.date)} small />
            <p><strong>{longDate(booking.date)}</strong>{booking.time ? ` at ${booking.time}` : ''}</p>
            <p><Level level={mazeOn(booking.date).level} /></p>
          </>
        ) : (
          <p>Choose a day to see its maze.</p>
        )}
        <p className="book__total" role="status"><span>Total</span> {pounds(price.total)}</p>
        {price.saved > 0 && <p>{price.families === 1 ? 'A family ticket' : `${price.families} family tickets`} saved you {pounds(price.saved)}.</p>}
        <button type="submit" className="button">Book this day</button>
        <p className="quiet">This is a demo. Nothing is sent, and there is nothing to pay.</p>
      </aside>
    </form>
  )
}

function Calendar({ now, selected, onSelect }) {
  const [month, setMonth] = useState((selected ?? openDays(now, 1)[0]).slice(0, 7))
  const first = now.date.slice(0, 7)
  const last = lastBookable(now.date).slice(0, 7)
  return (
    <fieldset id="day" tabIndex={-1} className="calendar">
      <legend>Day</legend>
      <div className="calendar__month">
        <button type="button" onClick={() => setMonth(monthAfter(month, -1))} disabled={month <= first} aria-label="Month before">←</button>
        <strong aria-live="polite">{monthName(`${month}-15`)}</strong>
        <button type="button" onClick={() => setMonth(monthAfter(month, 1))} disabled={month >= last} aria-label="Month after">→</button>
      </div>
      <table>
        <thead><tr>{WEEKDAYS.map((day) => <th key={day} scope="col">{day}</th>)}</tr></thead>
        <tbody>
          {monthGrid(month).map((week, i) => (
            <tr key={i}>
              {week.map((date, j) => (
                <td key={date ?? `blank-${j}`}>{date && <Day date={date} now={now} selected={date === selected} onSelect={onSelect} />}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </fieldset>
  )
}

function Day({ date, now, selected, onSelect }) {
  if (!bookable(date, now)) {
    const reason = !hoursOn(date) && date >= now.date ? closedReason(date) : 'Not bookable'
    return <span className="day day--off"><span aria-hidden="true">{dayNumber(date)}</span><span className="visually-hidden">{longDate(date)}: {reason}</span></span>
  }
  const { level } = mazeOn(date)
  return (
    <button type="button" className={`day day--${level.level}`} aria-pressed={selected} aria-label={`${longDate(date)}: ${level.name}`} onClick={() => onSelect(date)}>
      {dayNumber(date)}
      <Level level={level} showName={false} />
    </button>
  )
}

function Slots({ now, booking, onSelect }) {
  return (
    <fieldset id="time" tabIndex={-1}>
      <legend>Arrive at</legend>
      {booking.date ? (
        <div className="slots">
          {slotsOn(booking.date, now).map(({ time, left, past }) => {
            const room = left >= Math.max(1, size(booking))
            return (
              <label key={time} className={room ? 'slot' : 'slot slot--full'}>
                <input type="radio" name="time" value={time} checked={booking.time === time} disabled={!room} onChange={() => onSelect(time)} />
                <span>{time}</span>
                <small>{past ? 'Gone' : left === 0 ? 'Full' : left < 10 ? `${left} left` : 'Space'}</small>
              </label>
            )
          })}
        </div>
      ) : (
        <p>Choose a day first.</p>
      )}
    </fieldset>
  )
}

function Field({ id, label, problem, onChange, ...input }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {problem && <p className="problem" id={`${id}-problem`}>{problem}</p>}
      <input id={id} {...input} aria-invalid={Boolean(problem)} aria-describedby={problem ? `${id}-problem` : undefined} onChange={(e) => onChange(e.target.value)} />
    </div>
  )
}

function Ticket({ ticket, onAgain }) {
  const maze = mazeOn(ticket.date)
  const people = size(ticket)
  return (
    <section className="done">
      <h1>See you at the gate</h1>
      <div className="ticket">
        <MazePlan maze={maze} label={`The maze on ${longDate(ticket.date)}`} />
        <dl>
          <div><dt>Name</dt><dd>{ticket.name}</dd></div>
          <div><dt>Day</dt><dd>{longDate(ticket.date)}</dd></div>
          <div><dt>Arrive</dt><dd>{ticket.time}</dd></div>
          <div><dt>Party</dt><dd>{people === 1 ? '1 person' : `${people} people`}</dd></div>
          <div><dt>Maze</dt><dd><Level level={maze.level} /></dd></div>
          <div><dt>Reference</dt><dd>{ticket.reference}</dd></div>
        </dl>
      </div>
      <p>This is a demo ticket for a place that does not exist. Nothing was sent and nothing was charged.</p>
      <p className="actions">
        <Link to={`/walk?date=${ticket.date}`} className="button">Practise that day’s maze</Link>
        <button type="button" className="link" onClick={onAgain}>Change the booking</button>
      </p>
    </section>
  )
}
