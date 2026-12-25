import { Link } from '../lib/router.jsx'
import { useNow } from '../lib/useNow.js'
import { closedReason, hoursOn, longDate, openDays } from '../visit/calendar.js'
import { PRICES, pounds } from '../visit/booking.js'

export default function Visit() {
  const now = useNow()
  const hours = hoursOn(now.date)
  return (
    <>
      <section className="page-head">
        <h1>Wear boots. Allow an hour and a half.</h1>
        <p className="lead">
          {hours
            ? `Open today from ${hours.opens} to ${hours.closes}. Last entry is at ${hours.lastEntry}.`
            : `${closedReason(now.date)}. We open again on ${longDate(openDays(now, 1)[0])}.`}
        </p>
      </section>
      <div className="visit">
        <section aria-labelledby="hours">
          <h2 id="hours">Opening times</h2>
          <table>
            <thead><tr><th scope="col">When</th><th scope="col">Open</th><th scope="col">Last entry</th></tr></thead>
            <tbody>
              <tr><th scope="row">April to October, every day</th><td>10:00 to 17:30</td><td>16:00</td></tr>
              <tr><th scope="row">November to March, Wednesday to Sunday</th><td>10:00 to 15:30</td><td>14:00</td></tr>
              <tr><th scope="row">24 to 26 December and 1 January</th><td colSpan="2">Closed</td></tr>
            </tbody>
          </table>
        </section>
        <section aria-labelledby="prices">
          <h2 id="prices">Prices</h2>
          <table>
            <thead><tr><th scope="col">Ticket</th><th scope="col">Price</th></tr></thead>
            <tbody>
              <tr><th scope="row">Adult</th><td>{pounds(PRICES.adult)}</td></tr>
              <tr><th scope="row">Child, 4 to 15</th><td>{pounds(PRICES.child)}</td></tr>
              <tr><th scope="row">Family, two adults and up to three children</th><td>{pounds(PRICES.family)}</td></tr>
              <tr><th scope="row">Under 4, and carers</th><td>Free</td></tr>
            </tbody>
          </table>
          <p>We work out the cheapest mix when you book. <Link to="/book">Choose a day</Link></p>
        </section>
        <section aria-labelledby="access">
          <h2 id="access">Getting round</h2>
          <p>
            Paths are gravel, 1.5 metres wide and level, and every gate opens to the full width. Wheelchairs with chunky tyres do
            best after rain. The mound has a ramp as well as steps.
          </p>
          <p>
            Stuck, tired or fed up? Every bench has a number. Ring the bell beside it and the keeper will come and walk you out.
            Nobody will ask how long you were in there.
          </p>
        </section>
        <section aria-labelledby="there">
          <h2 id="there">Getting here</h2>
          <p>
            Leominster station is four miles away. The village bus stops at the lane end three times a day, and the driver will tell
            you when. There is free parking for 60 cars, and a rack for bikes by the ticket hut.
          </p>
          <p>Dogs are welcome on a lead. They are usually better at it than you are.</p>
        </section>
      </div>
    </>
  )
}
