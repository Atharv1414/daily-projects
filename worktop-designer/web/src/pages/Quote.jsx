import { useState } from 'react'
import { ApiError, newIdempotencyKey, paths, request, useResource } from '../api.js'
import CapacityChart from '../components/CapacityChart.jsx'
import NestingStrip from '../components/NestingStrip.jsx'
import PlanDrawing from '../components/PlanDrawing.jsx'
import PriceTicket from '../components/PriceTicket.jsx'
import { searchFromDesign } from '../lib/designUrl.js'
import { hours, longDay, pounds, weekLabel } from '../lib/format.js'
import { Link } from '../router.jsx'

function Booking({ quote, onBooked }) {
  const weeks = useResource(paths.weeks(quote.price.workshop_hours_tenths))
  const [picked, setPicked] = useState(null)
  const [key, setKey] = useState(null)
  const [state, setState] = useState({ status: 'idle', error: null })

  if (weeks.status === 'loading') return <p className="status status--loading">Checking the workshop diary…</p>
  if (weeks.status === 'error') {
    return (
      <p className="notice notice--error" role="alert">
        {weeks.error.message}{' '}
        <button type="button" className="link-button" onClick={weeks.reload}>
          Try again
        </button>
      </p>
    )
  }

  async function book(event) {
    event.preventDefault()
    if (!picked) {
      setState({ status: 'idle', error: 'Choose a week first.' })
      return
    }
    setState({ status: 'saving', error: null })
    try {
      const result = await request(paths.booking(quote.ref), { method: 'POST', body: { week_start: picked }, headers: { 'Idempotency-Key': key } })
      onBooked(result)
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      const message =
        err.code === 'week_full'
          ? `Another job has just taken the last hours in the week of ${weekLabel(picked)}. We have refreshed the diary; please choose again.`
          : err.message
      setState({ status: 'error', error: message })
      if (err.code === 'week_full') {
        setPicked(null)
        weeks.reload()
      }
    }
  }

  return (
    <form onSubmit={book} className="booking" noValidate>
      <p>
        Your worktop needs about <strong>{hours(quote.price.workshop_hours_tenths)}</strong> at the bench. We order and acclimatise
        the boards first, so the earliest week we can offer is {weekLabel(weeks.data.earliest_offered)}.
      </p>
      <CapacityChart report={weeks.data} picked={picked} onPick={(w) => { setPicked(w); setKey(newIdempotencyKey()) }} name="booking-week" />
      {state.error ? (
        <p className="notice notice--error" role="alert">
          {state.error}
        </p>
      ) : null}
      <button type="submit" className="button" disabled={state.status === 'saving'}>
        {state.status === 'saving' ? 'Booking…' : picked ? `Book the week of ${weekLabel(picked)}` : 'Book a week'}
      </button>
      <p className="hint">Booking holds the bench time. In real life we would then ask for the {pounds(quote.price.deposit_pence)} deposit.</p>
    </form>
  )
}

export default function Quote({ refCode }) {
  const res = useResource(paths.quote(refCode))
  const [booked, setBooked] = useState(null)
  if (res.status === 'loading') return <p className="status status--loading">Fetching quote {refCode}…</p>
  if (res.status === 'error') {
    return (
      <div className="page-head">
        <h1>{res.error.status === 404 ? 'We cannot find that quote' : 'Something went wrong'}</h1>
        <p className="lede">
          {res.error.status === 404 ? `There is no quote ${refCode}. Check the reference in your email, or ` : `${res.error.message} You can `}
          <Link to="/design">start a new drawing</Link>.
        </p>
      </div>
    )
  }
  const quote = booked ?? res.data
  const editHref = `/design${searchFromDesign(quote.design, { ref: quote.ref, rev: quote.revision })}`
  return (
    <div className="quote">
      <header className="page-head">
        <p className="eyebrow">
          Quote {quote.ref} · revision {quote.revision} · <span className={`badge badge--${quote.status}`}>{quote.status === 'booked' ? 'Booked' : 'Draft'}</span>
        </p>
        <h1>Your worktop, {quote.customer.name.split(' ')[0]}</h1>
        <p className="lede">
          Total <strong>{pounds(quote.price.total_pence)}</strong> including VAT and delivery.
          {quote.status === 'draft' ? (
            <>
              {' '}
              Not quite right? <Link to={editHref}>Change the drawing</Link> and we will save it as revision {quote.revision + 1}.
            </>
          ) : null}
        </p>
      </header>
      <div className="quote__grid">
        <div className="board__sheet">
          <PlanDrawing design={quote.design} title={`Plan of quote ${quote.ref}`} />
        </div>
        <PriceTicket price={quote.price} caption={`Quote ${quote.ref}`} />
        <NestingStrip nesting={quote.price.nesting} timber={quote.design.timber} />
        <section aria-labelledby="history-title" className="history">
          <h2 id="history-title">Revisions</h2>
          <ol reversed>
            {[...quote.history].reverse().map((h) => (
              <li key={h.revision}>
                <span className="history__rev">Rev {h.revision}</span> {h.note || 'No note'} · {pounds(h.total_pence)}
              </li>
            ))}
          </ol>
        </section>
      </div>
      <section aria-labelledby="book-title" className="quote__book">
        <h2 id="book-title">{quote.booking ? 'Booked into the workshop' : 'Book your workshop week'}</h2>
        {quote.booking ? (
          <p className="notice notice--ok" role="status">
            Your worktop is booked for the week beginning <strong>{longDay(quote.booking.week_start)}</strong> ({hours(quote.booking.hours_tenths)} of
            bench time). The drawing is now fixed; call us if anything changes.
          </p>
        ) : (
          <Booking quote={quote} onBooked={setBooked} />
        )}
      </section>
    </div>
  )
}
