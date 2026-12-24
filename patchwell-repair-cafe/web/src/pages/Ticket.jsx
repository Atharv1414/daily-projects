import { useEffect, useState } from 'react'
import { call, useApi } from '../api.js'
import Exploded from '../components/Exploded.jsx'
import Status from '../components/Status.jsx'
import { recall, remember } from '../lib/store.js'
import { OUTCOMES, clock, longDate } from '../lib/words.js'
import { Link } from '../router.jsx'

const STATUS = {
  booked: 'Booked. Come five minutes early and look for the button sign.',
  mending: 'On the bench now.',
  done: 'Finished.',
}

function Lookup({ onFound }) {
  const [ref, setRef] = useState('')
  const [code, setCode] = useState('')
  const [error, setError] = useState(null)

  const submit = async (event) => {
    event.preventDefault()
    setError(null)
    try {
      const ticket = await call(`/bookings/${encodeURIComponent(ref.trim() || '-')}`, { headers: { 'x-ticket-code': code.trim() } })
      onFound(ticket, code.trim())
    } catch (problem) {
      setError(problem)
    }
  }

  return (
    <form className="lookup" onSubmit={submit}>
      {error && <Status error={error} />}
      <div className="field">
        <label htmlFor="ref">Ticket number</label>
        <p className="field__hint" id="ref-hint">It starts with PC, like PC-1234</p>
        <input id="ref" value={ref} aria-describedby="ref-hint" autoComplete="off" onChange={(e) => setRef(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="code">Code</label>
        <p className="field__hint" id="code-hint">A bird and four letters or numbers</p>
        <input id="code" value={code} aria-describedby="code-hint" autoComplete="off" onChange={(e) => setCode(e.target.value)} />
      </div>
      <button className="button" type="submit">Find my ticket</button>
    </form>
  )
}

export default function Ticket() {
  const [saved, setSaved] = useState(() => recall('ticket'))
  const [ticket, setTicket] = useState(null)
  const [error, setError] = useState(null)
  const [asking, setAsking] = useState(false)
  const [cancelled, setCancelled] = useState(false)
  const items = useApi('/items')

  useEffect(() => {
    if (!saved || ticket) return undefined
    let current = true
    call(`/bookings/${saved.ref}`, { headers: { 'x-ticket-code': saved.code } })
      .then((found) => current && setTicket(found))
      .catch((problem) => {
        if (!current) return
        if (problem.status === 401) {
          remember('ticket', null) // cancelled from another tab
          setSaved(null)
        } else setError(problem)
      })
    return () => {
      current = false
    }
  }, [saved, ticket])

  const found = (next, code) => {
    const keep = { ref: next.ref, code }
    remember('ticket', keep)
    setSaved(keep)
    setTicket(next)
  }

  const forget = () => {
    remember('ticket', null)
    setSaved(null)
    setTicket(null)
    setAsking(false)
    setError(null)
  }

  const cancel = async () => {
    try {
      await call(`/bookings/${ticket.ref}`, { method: 'DELETE', headers: { 'x-ticket-code': saved.code } })
      forget()
      setCancelled(true)
    } catch (problem) {
      setAsking(false)
      setError(problem)
    }
  }

  if (cancelled) {
    return (
      <div className="page page--narrow">
        <h1>Cancelled</h1>
        <p className="lede" role="status">Thanks for telling us. Somebody else can have the bench.</p>
        <p><Link className="button" to="/mend">Book something else</Link></p>
      </div>
    )
  }
  if (!saved) {
    return (
      <div className="page page--narrow">
        <h1>My ticket</h1>
        <p className="lede">Check your time, or let us know you can&rsquo;t come.</p>
        <Lookup onFound={found} />
      </div>
    )
  }

  const item = items.data?.items.find((i) => i.id === ticket?.item)
  const part = item?.parts.find((p) => p.id === ticket.part)
  if (!ticket || !item) {
    return (
      <div className="page page--narrow">
        <h1>My ticket</h1>
        <Status error={error ?? items.error} />
      </div>
    )
  }

  return (
    <div className="page page--narrow">
      <h1>{saved.fresh ? `See you there, ${ticket.name}` : 'My ticket'}</h1>
      {error && <Status error={error} />}
      <article className="ticket">
        <div className="ticket__main">
          <p className="ticket__when">{longDate(ticket.session)}, <span>{clock(ticket.start)}</span></p>
          <p>{STATUS[ticket.status]} {ticket.outcome && `${OUTCOMES[ticket.outcome].long}.`}</p>
          <dl>
            <div><dt>With</dt><dd>{ticket.repairer}, at The Old Drill Hall</dd></div>
            <div><dt>Bringing</dt><dd>{item.name}: {part.name.toLowerCase()}</dd></div>
            {part.bring !== 'Nothing extra' && <div><dt>And</dt><dd>{part.bring}</dd></div>}
            {ticket.note && <div><dt>You said</dt><dd>{ticket.note}</dd></div>}
          </dl>
        </div>
        <div className="ticket__stub">
          <Exploded item={ticket.item} open={0} picked={ticket.part} />
          <p>Ticket <strong>{ticket.ref}</strong></p>
          <p>Code <strong>{saved.code.toUpperCase()}</strong></p>
        </div>
      </article>
      {saved.fresh && <p>Take a photo of this. The code is the only way back to your booking, and we don&rsquo;t keep a copy of it.</p>}
      {ticket.status === 'booked' && !asking && (
        <p className="ticket__actions">
          <button type="button" className="button button--quiet" onClick={() => setAsking(true)}>I can&rsquo;t come</button>
          <button type="button" className="link" onClick={forget}>Look up a different ticket</button>
        </p>
      )}
      {asking && (
        <div className="problem" role="group" aria-label="Cancel this booking">
          <p><strong>Give up your bench on {longDate(ticket.session)}?</strong> You can book again, but this time may be gone.</p>
          <p className="problem__others">
            <button type="button" className="button" onClick={cancel}>Cancel my booking</button>
            <button type="button" className="button button--quiet" onClick={() => setAsking(false)}>Keep it</button>
          </p>
        </div>
      )}
    </div>
  )
}
