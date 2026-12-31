import { useState } from 'react'

import BookingForm from '../components/BookingForm.jsx'
import diary from '@contract/demo-diary.json'
import { kilns } from '../lib/firing.js'

const TYPE_LABEL = { bisque: 'Bisque', glaze: 'Glaze', stoneware: 'Stoneware glaze' }

export default function Diary({ kiln, onChange }) {
  const [chosen, setChosen] = useState(null)
  const firings = diary.firings.filter((firing) => (kiln ? firing.kiln_id === kiln : true))
  const open = firings.filter((firing) => firing.status === 'open')
  const selected = open.find((firing) => firing.id === chosen) ?? null

  return (
    <div className="wrap">
      <h1>Kiln diary</h1>
      <p className="lede">
        {open.length} firings are still taking work. Space is shown in litres of shelf: a mug is
        about two, a dinner plate four, a tall vase eight.
      </p>

      <label className="field" htmlFor="kiln-filter" style={{ maxWidth: '22rem' }}>
        <span>Kiln</span>
        <select
          id="kiln-filter"
          value={kiln ?? ''}
          onChange={(event) => {
            setChosen(null)
            onChange({ kiln: event.target.value || null })
          }}
        >
          <option value="">All three</option>
          {kilns.map((entry) => (
            <option key={entry.id} value={entry.id}>
              {entry.name} — {entry.capacity_litres} litres
            </option>
          ))}
        </select>
      </label>

      <div className="diary">
        {firings.map((firing) => {
          const share = firing.booked_litres / firing.capacity_litres
          return (
            <article key={firing.id} className="panel firing">
              <h3>
                {TYPE_LABEL[firing.type]} · cone {firing.cone}
              </h3>
              <p className="firing__when">
                {firing.kiln_name} ·{' '}
                {new Date(firing.starts_at).toLocaleDateString('en-GB', {
                  weekday: 'short',
                  day: 'numeric',
                  month: 'long',
                })}
              </p>
              <div
                className="gauge"
                role="img"
                aria-label={`${Math.round(share * 100)}% of the shelf space is booked`}
              >
                <span style={{ width: `${Math.round(share * 100)}%` }} />
              </div>
              <p className="firing__when">
                {firing.remaining_litres} of {firing.capacity_litres} litres free ·{' '}
                {firing.bookings} {firing.bookings === 1 ? 'member' : 'members'} packed
              </p>
              {firing.status === 'open' ? (
                <button
                  type="button"
                  className="button"
                  onClick={() => setChosen(firing.id)}
                  aria-label={`Book space in the ${TYPE_LABEL[firing.type]} firing in ${firing.kiln_name} on ${new Date(firing.starts_at).toLocaleDateString('en-GB')}`}
                >
                  Book space
                </button>
              ) : (
                <p className="chip" style={{ alignSelf: 'start' }}>
                  {firing.status === 'loading' ? 'Being packed now' : firing.status}
                </p>
              )}
            </article>
          )
        })}
      </div>

      {selected && (
        <section style={{ marginTop: '2rem' }} aria-live="polite">
          <BookingForm firing={selected} />
        </section>
      )}
    </div>
  )
}
