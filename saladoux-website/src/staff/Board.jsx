import { useState } from 'react'
import { inSentence, relativeDate } from '../lib/hours.js'
import { money } from '../lib/money.js'
import { ACTIVE } from '../lib/order.js'
import { sayTime, toMinutes } from '../lib/slots.js'
import { testSound } from './device.js'

const NEXT = { paid: ['preparing', 'Start making'], preparing: ['ready', 'Mark ready'], ready: ['collected', 'Mark collected'] }
const LABEL = { paid: 'New', preparing: 'Being made', ready: 'Ready', collected: 'Collected', cancelled: 'Cancelled' }

function Ticket({ order, due, onMove }) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const next = NEXT[order.status]
  const move = async (status) => {
    setBusy(true)
    await onMove(order.id, status)
    setBusy(false)
    setAsking(false)
  }
  return (
    <li className={`ticket ticket--${due ? 'due' : order.status}`}>
      <header>
        <h3><span className="ticket__number">{order.number}</span> {order.name || 'Details deleted'}</h3>
        <span className="ticket__status">{due ? 'Start now' : LABEL[order.status]}{order.refunded ? ', refunded' : ''}</span>
      </header>
      {order.notes ? <p className="ticket__note"><b>Note</b> {order.notes}</p> : null}
      <ul className="ticket__lines">
        {order.lines.map((l, i) => (
          <li key={i}>
            <b>{l.qty} × {l.name}</b>
            {l.salads.length ? <ul>{[...l.salads, ...l.toppings.map((t) => `+ ${t}`)].map((s) => <li key={s}>{s}</li>)}</ul> : null}
            <p className="ticket__allergens">{l.allergens === null ? 'Allergens not set' : l.allergens.length ? <><b>Contains</b> {l.allergens.join(', ')}</> : 'None of the 14 allergens in the ingredients'}</p>
          </li>
        ))}
      </ul>
      <footer>
        {order.phone ? <a href={`tel:${order.phone.replace(/\s/g, '')}`}>{order.phone}</a> : null}
        <span>{money(order.total)}</span>
      </footer>
      {next && !asking ? (
        <div className="ticket__acts">
          <button type="button" className="act" disabled={busy} onClick={() => move(next[0])}>{next[1]}<span className="sr-only">: order {order.number}</span></button>
          <button type="button" className="act act--quiet" onClick={() => setAsking(true)}>Cancel<span className="sr-only"> order {order.number}</span></button>
        </div>
      ) : null}
      {asking ? (
        <div className="ticket__ask" role="group" aria-label={`Cancel order ${order.number}`}>
          <p>Refund {money(order.total)} to {order.name} and email them? This can’t be undone.</p>
          <div className="ticket__acts">
            <button type="button" className="act act--bad" disabled={busy} onClick={() => move('cancelled')}>Refund and cancel</button>
            <button type="button" className="act act--quiet" onClick={() => setAsking(false)}>Keep order</button>
          </div>
        </div>
      ) : null}
    </li>
  )
}

/** "in 15 min", for times close enough to matter. */
function away(minutes) {
  if (minutes > 60) return ''
  return minutes > 0 ? `in ${minutes} min` : minutes === 0 ? 'now' : `${-minutes} min ago`
}

export default function Board({ board, load, call, onDate }) {
  const [showDone, setShowDone] = useState(false)
  const [asked, setAsked] = useState(null) // the switch moves at once, and moves back if the server says no
  if (!board) return <p>Loading orders…</p>
  const paused = asked ?? board.paused
  const move = async (id, status) => {
    await call(`/orders/${id}/status`, { method: 'POST', body: { status } })
    await load()
  }
  const setPaused = async (next) => {
    setAsked(next)
    await call('/paused', { method: 'PUT', body: { paused: next } })
    await load()
    setAsked(null)
  }
  const isToday = board.date === board.today
  const days = [...new Set([board.today, ...board.waiting.map((d) => d.date), board.date])].sort()
  const active = board.orders.filter((o) => ACTIVE.includes(o.status))
  const done = board.orders.filter((o) => !ACTIVE.includes(o.status))
  return (
    <>
      <div className="tools">
        <div className="days" role="group" aria-label="Day">
          {days.map((d) => {
            const count = board.waiting.find((w) => w.date === d)?.count ?? 0
            return <button key={d} type="button" aria-pressed={d === board.date} onClick={() => onDate(d === board.today ? '' : d)}>{relativeDate(d, board.today)} <span>{count}</span></button>
          })}
        </div>
        <div className="tools__right">
          <button type="button" className="act act--quiet" onClick={testSound}>Test the sound</button>
          <label className="switch">
            <input type="checkbox" checked={!paused} onChange={(e) => setPaused(!e.target.checked)} />
            <span>Taking online orders{paused ? <small>Starts again by itself tomorrow</small> : null}</span>
          </label>
        </div>
      </div>
      {active.length ? null : <p className="empty">No orders waiting for {inSentence(board.date, board.today).replace(/^on /, '')}. New ones appear here by themselves.</p>}
      {[...new Set(active.map((o) => o.time))].map((time) => {
        const minutes = toMinutes(time) - board.minutes
        return (
          <section key={time} aria-labelledby={`at-${time}`}>
            <h2><span id={`at-${time}`}>{sayTime(time)}</span> {isToday ? <small>{away(minutes)}</small> : null}</h2>
            <ul className="tickets">
              {active.filter((o) => o.time === time).map((o) => <Ticket key={o.id} order={o} due={isToday && o.status === 'paid' && minutes <= board.notice} onMove={move} />)}
            </ul>
          </section>
        )
      })}
      {done.length ? (
        <section>
          <button type="button" className="act act--quiet" aria-expanded={showDone} onClick={() => setShowDone((s) => !s)}>{showDone ? 'Hide' : 'Show'} {done.length} finished</button>
          {showDone ? <ul className="tickets">{done.map((o) => <Ticket key={o.id} order={o} onMove={move} />)}</ul> : null}
        </section>
      ) : null}
    </>
  )
}
