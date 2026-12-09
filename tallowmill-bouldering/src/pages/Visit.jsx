import { useState } from 'react'
import SpotlightCard from '../components/bits/SpotlightCard.jsx'
import { HOURS, INDUCTION, PRICES, SHOE_HIRE, addDays, formatDay, londonToday, pounds, typicalBusyness } from '../lib/booking.js'

const MEMBERSHIPS = [
  { name: 'Ten-visit card', price: 11500, note: 'Any session, valid for a year. Share it with a friend.' },
  { name: 'Monthly', price: 4600, note: 'Unlimited climbing, 10% off at the café, rolling month to month.' },
  { name: 'Monthly off-peak', price: 3400, note: 'Weekdays before 17:00. Ideal for shift workers and students.' },
]

export default function Visit() {
  const today = londonToday()
  const days = Array.from({ length: 7 }, (_, i) => addDays(today, i))
  const [day, setDay] = useState(today)
  const busy = typicalBusyness(day)

  return (
    <div className="visit">
      <header className="pagehead">
        <p className="eyebrow">Prices, hours and how to get here</p>
        <h1>Plan your visit</h1>
        <p className="lede">Pay per session or join. Peak is weekday evenings from 17:00 and all weekend.</p>
      </header>

      <section aria-labelledby="prices-title">
        <h2 id="prices-title">Single sessions</h2>
        <div className="tablewrap">
          <table className="prices">
            <caption className="visually-hidden">Price per two-hour session</caption>
            <thead>
              <tr>
                <th scope="col">Who</th>
                <th scope="col">Off-peak</th>
                <th scope="col">Peak</th>
              </tr>
            </thead>
            <tbody>
              {Object.values(PRICES).map((p) => (
                <tr key={p.label}>
                  <th scope="row">{p.label}</th>
                  <td>{pounds(p.offPeak)}</td>
                  <td>{pounds(p.peak)}</td>
                </tr>
              ))}
              <tr>
                <th scope="row">Shoe hire</th>
                <td colSpan="2">{pounds(SHOE_HIRE)}</td>
              </tr>
              <tr>
                <th scope="row">Induction (first visit)</th>
                <td colSpan="2">{pounds(INDUCTION)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="members-title">
        <h2 id="members-title">Climb more, pay less</h2>
        <ul className="members">
          {MEMBERSHIPS.map((m) => (
            <li key={m.name}>
              <SpotlightCard className="member">
                <h3>{m.name}</h3>
                <p className="member__price">{pounds(m.price)}</p>
                <p>{m.note}</p>
              </SpotlightCard>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="busy-title" className="busy">
        <h2 id="busy-title">How busy is it?</h2>
        <label>
          Day
          <select value={day} onChange={(e) => setDay(e.target.value)}>
            {days.map((d) => (
              <option key={d} value={d}>
                {formatDay(d)}
              </option>
            ))}
          </select>
        </label>
        <figure>
          <svg viewBox={`0 0 ${busy.length * 40} 150`} role="img" aria-labelledby="busy-caption" className="busy__chart">
            {busy.map((b, i) => (
              <g key={b.hour}>
                <rect x={i * 40 + 6} y={120 - b.level * 100} width="28" height={b.level * 100} rx="3" className={b.level > 0.7 ? 'busy__bar busy__bar--high' : 'busy__bar'} />
                <text x={i * 40 + 20} y="140" textAnchor="middle" className="busy__hour">
                  {b.hour}
                </text>
              </g>
            ))}
          </svg>
          <figcaption id="busy-caption">
            Typical number of climbers by hour on a {formatDay(day).split(' ')[0]}. Quietest at{' '}
            {busy.reduce((a, b) => (b.level < a.level ? b : a)).hour}:00, busiest at {busy.reduce((a, b) => (b.level > a.level ? b : a)).hour}:00.
          </figcaption>
        </figure>
      </section>

      <section aria-labelledby="hours-title" className="hours">
        <h2 id="hours-title">Opening hours</h2>
        <dl>
          <div>
            <dt>Monday to Friday</dt>
            <dd>
              {HOURS.weekday.open}:00 to {HOURS.weekday.close}:00
            </dd>
          </div>
          <div>
            <dt>Saturday and Sunday</dt>
            <dd>
              0{HOURS.weekend.open}:00 to {HOURS.weekend.close}:00
            </dd>
          </div>
          <div>
            <dt>Christmas Day and Boxing Day</dt>
            <dd>Closed</dd>
          </div>
        </dl>
        <h2>Getting here</h2>
        <p>Chandlers Yard is five minutes on foot from Ashby Fold station, past the canal basin. The 22 and 22A buses stop outside. There are 14 bike stands under cover and no car park, sorry: the mill was built before cars.</p>
      </section>
    </div>
  )
}
