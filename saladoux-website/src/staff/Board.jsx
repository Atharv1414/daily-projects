import { useCallback, useEffect, useRef, useState } from 'react'
import { inSentence, relativeDate } from '../lib/hours.js'
import { money } from '../lib/money.js'
import { ACTIVE } from '../lib/order.js'
import { sayTime } from '../lib/slots.js'

const NEXT = { paid: ['preparing', 'Start making'], preparing: ['ready', 'Mark ready'], ready: ['collected', 'Mark collected'] }
const LABEL = { paid: 'New', preparing: 'Being made', ready: 'Ready', collected: 'Collected', cancelled: 'Cancelled, refunded' }

/** Two short notes. Browsers only allow sound after someone has touched the page, which signing in does. */
function chime() {
  try {
    const audio = new AudioContext()
    for (const [at, hz] of [[0, 660], [0.18, 880]]) {
      const note = audio.createOscillator()
      const volume = audio.createGain()
      note.frequency.value = hz
      volume.gain.setValueAtTime(0.25, audio.currentTime + at)
      volume.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + at + 0.4)
      note.connect(volume).connect(audio.destination)
      note.start(audio.currentTime + at)
      note.stop(audio.currentTime + at + 0.4)
    }
    setTimeout(() => audio.close(), 1000)
  } catch {
    // No sound on this device; the new order still shows.
  }
}

function Ticket({ order, onMove }) {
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
    <li className={`ticket ticket--${order.status}`}>
      <header>
        <h3><span className="ticket__number">{order.number}</span> {order.name || 'Details deleted'}</h3>
        <span className="ticket__status">{LABEL[order.status]}</span>
      </header>
      {order.notes ? <p className="ticket__note"><b>Note</b> {order.notes}</p> : null}
      <ul className="ticket__lines">
        {order.lines.map((l, i) => (
          <li key={i}>
            <b>{l.qty} × {l.name}</b>
            {l.salads.length ? <ul>{[...l.salads, ...l.toppings.map((t) => `+ ${t}`)].map((s) => <li key={s}>{s}</li>)}</ul> : null}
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
          <p>Refund {money(order.total)} to {order.name}? This can’t be undone.</p>
          <div className="ticket__acts">
            <button type="button" className="act act--bad" disabled={busy} onClick={() => move('cancelled')}>Refund and cancel</button>
            <button type="button" className="act act--quiet" onClick={() => setAsking(false)}>Keep order</button>
          </div>
        </div>
      ) : null}
    </li>
  )
}

export default function Board({ call }) {
  const [board, setBoard] = useState(null)
  const [date, setDate] = useState('')
  const [showDone, setShowDone] = useState(false)
  const seen = useRef(null)

  const load = useCallback(async () => {
    const latest = await call(`/board${date ? `?date=${date}` : ''}`)
    if (!latest) return
    const waiting = latest.waiting.reduce((n, d) => n + d.count, 0)
    const fresh = latest.orders.filter((o) => o.status === 'paid').map((o) => o.id)
    if (seen.current?.date === latest.date && fresh.some((id) => !seen.current.ids.has(id))) chime()
    seen.current = { date: latest.date, ids: new Set(latest.orders.map((o) => o.id)) }
    document.title = waiting ? `(${waiting}) Orders · Saladoux staff` : 'Orders · Saladoux staff'
    setBoard(latest)
  }, [call, date])
  useEffect(() => {
    load()
    const timer = setInterval(load, 8000)
    return () => clearInterval(timer)
  }, [load])

  if (!board) return <p>Loading orders…</p>
  const move = async (id, status) => {
    await call(`/orders/${id}/status`, { method: 'POST', body: { status } })
    await load()
  }
  const setPaused = async (paused) => {
    setBoard((b) => ({ ...b, paused }))
    await call('/paused', { method: 'PUT', body: { paused } })
    await load()
  }
  const days = [...new Set([board.today, ...board.waiting.map((d) => d.date), board.date])].sort()
  const active = board.orders.filter((o) => ACTIVE.includes(o.status))
  const done = board.orders.filter((o) => !ACTIVE.includes(o.status))
  const byTime = Map.groupBy(active, (o) => o.time)
  return (
    <>
      <div className="tools">
        <div className="days" role="group" aria-label="Day">
          {days.map((d) => {
            const count = board.waiting.find((w) => w.date === d)?.count ?? 0
            return <button key={d} type="button" aria-pressed={d === board.date} onClick={() => setDate(d)}>{relativeDate(d, board.today)} <span>{count}</span></button>
          })}
        </div>
        <label className="switch">
          <input type="checkbox" checked={!board.paused} onChange={(e) => setPaused(!e.target.checked)} />
          <span>Taking online orders</span>
        </label>
      </div>
      {active.length ? null : <p className="empty">No orders waiting for {inSentence(board.date, board.today).replace(/^on /, '')}. New ones appear here by themselves.</p>}
      {[...byTime].map(([time, orders]) => (
        <section key={time} aria-labelledby={`at-${time}`}>
          <h2 id={`at-${time}`}>{sayTime(time)}</h2>
          <ul className="tickets">{orders.map((o) => <Ticket key={o.id} order={o} onMove={move} />)}</ul>
        </section>
      ))}
      {done.length ? (
        <section>
          <button type="button" className="act act--quiet" aria-expanded={showDone} onClick={() => setShowDone((s) => !s)}>{showDone ? 'Hide' : 'Show'} {done.length} finished</button>
          {showDone ? <ul className="tickets">{done.map((o) => <Ticket key={o.id} order={o} onMove={move} />)}</ul> : null}
        </section>
      ) : null}
    </>
  )
}
