import { SERVICES, staffOf } from '../lib/diary.js'
import { Link } from '../router.jsx'

const TEXT = {
  check: ['For anyone who keeps saying “pardon”, or hasn’t been tested in two years.', 'You leave with your chart and a plain explanation. There is nothing to buy on the day.'],
  wax: ['Gentle suction, with a camera so you can watch if you like.', 'If we find no wax there is no charge. Please don’t use cotton buds beforehand.'],
  fitting: ['For aids you have already chosen with us. The price is included in the aids.', 'We measure the sound inside your own ear and adjust to that. Booked with a follow-up two to four weeks later, once you know what bothers you.'],
  tinnitus: ['An unhurried hour about the ringing, what sets it off and what helps.', 'With Odile Fairweather, who has had it herself since she was thirty.'],
}

export default function Services() {
  return (
    <>
      <header className="page-head">
        <h1>Visits and prices</h1>
        <p>Four kinds of visit. The price shown is the whole price.</p>
      </header>
      <table className="prices">
        <caption className="visually-hidden">Visits, how long they take and what they cost</caption>
        <thead><tr><th scope="col">Visit</th><th scope="col">What it is</th><th scope="col">Time</th><th scope="col">Price</th><td /></tr></thead>
        <tbody>
          {SERVICES.filter((s) => s.on_its_own).map((s) => (
            <tr key={s.code}>
              <th scope="row">{s.name}</th>
              <td><p>{TEXT[s.code][0]}</p><p>{TEXT[s.code][1]}</p></td>
              <td data-label="Time">{s.quarters * 15} min</td>
              <td data-label="Price">{s.price_pounds ? `£${s.price_pounds}` : 'Included'}</td>
              <td><Link to={`/book?service=${s.code}`} aria-label={`Book ${s.name.toLowerCase()}`}>Book</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
      <section className="aside">
        <h2>You may not need us</h2>
        <p>
          The NHS tests hearing and provides aids free of charge. Ask your GP practice, or refer yourself if your area allows it. People
          usually come to {staffOf(1).name} and colleagues for a sooner date, longer visits, or a second opinion.
        </p>
      </section>
    </>
  )
}
