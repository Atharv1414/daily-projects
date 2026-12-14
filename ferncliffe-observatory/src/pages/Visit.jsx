import { useEffect, useState } from 'react'
import MoonGlyph from '../components/MoonGlyph.jsx'
import { bookedFor, cancelBooking, loadBookings } from '../lib/bookings.js'
import { useNow } from '../lib/now.js'
import { replaceQuery } from '../lib/router.js'
import { publicSessions, spacesLeft } from '../lib/sessions.js'
import { PRICES, gbp } from '../lib/tickets.js'
import { formatDate, formatTime, isoDate } from '../lib/time.js'

const FILTERS = [
  ['all', 'All evenings'],
  ['deep', 'Deep-sky nights'],
  ['moon', 'Moon and planets nights'],
]

export default function Visit({ query }) {
  const now = useNow()
  const [theme, setTheme] = useState(FILTERS.some(([k]) => k === query.theme) ? query.theme : 'all')
  const [bookings, setBookings] = useState(loadBookings)
  useEffect(() => replaceQuery('/visit', { theme: theme === 'all' ? undefined : theme }), [theme])

  const sessions = publicSessions(isoDate(now), 8)
  const shown = sessions.filter((s) => theme === 'all' || s.theme === theme)
  const mine = bookings.filter((b) => sessions.some((s) => s.id === b.session) || b.session >= isoDate(now))

  return (
    <div className="page visit">
      <header>
        <p className="eyebrow">Public evenings</p>
        <h1>Visit the observatory</h1>
        <p className="lede">Two hours at the eyepiece with a volunteer, a tour of the sky by laser pointer and a hot drink in the warm room. We pick the targets on the night, and the Moon picks the theme.</p>
      </header>

      <div className="visit__grid">
        <section aria-labelledby="dates-title" className="visit__dates">
          <h2 id="dates-title">Dates for the next eight weeks</h2>
          <fieldset className="chips">
            <legend className="visually-hidden">Show</legend>
            {FILTERS.map(([key, label]) => (
              <label key={key} className="chip">
                <input type="radio" name="theme-filter" value={key} checked={theme === key} onChange={() => setTheme(key)} />
                <span>{label}</span>
              </label>
            ))}
          </fieldset>
          <p className="visit__count" aria-live="polite">{shown.length} {shown.length === 1 ? 'evening' : 'evenings'}</p>
          {shown.length === 0 ? (
            <p className="empty">No {theme === 'deep' ? 'deep-sky' : 'Moon'} evenings in the next eight weeks. Try “All evenings”.</p>
          ) : (
            <ol className="sessions">
              {shown.map((s) => {
                const left = spacesLeft(s, bookedFor(s.id, bookings))
                return (
                  <li key={s.id} className={`session session--${s.theme}`}>
                    <MoonGlyph illumination={s.moon.illumination} waxing={s.moon.waxing} size={40} label={`Moon ${Math.round(s.moon.illumination * 100)}% lit`} />
                    <div className="session__what">
                      <h3>{formatDate(s.start)}</h3>
                      <p><strong>{s.title}</strong> · doors {formatTime(s.start)}, ends {formatTime(s.end)}</p>
                      <p className={`session__left ${left <= 4 ? 'session__left--low' : ''}`}>{left === 0 ? 'Full' : `${left} of ${s.capacity} places left`}</p>
                    </div>
                    {left > 0 ? (
                      <a className="button button--small" href={`#/book/${s.id}`} aria-label={`Book ${formatDate(s.start)}`}>Book</a>
                    ) : (
                      <span className="session__full">Full</span>
                    )}
                  </li>
                )
              })}
            </ol>
          )}
        </section>

        <aside className="visit__aside">
          <section aria-labelledby="prices-title" className="panel">
            <h2 id="prices-title">Prices</h2>
            <table className="prices">
              <tbody>
                <tr><th scope="row">Adult</th><td>{gbp(PRICES.adult)}</td></tr>
                <tr><th scope="row">Concession</th><td>{gbp(PRICES.concession)}</td></tr>
                <tr><th scope="row">Child (5 to 15)</th><td>{gbp(PRICES.child)}</td></tr>
                <tr><th scope="row">Family (2 adults, 2 children)</th><td>{gbp(PRICES.family)}</td></tr>
                <tr><th scope="row">Under 5s and carers</th><td>Free</td></tr>
              </tbody>
            </table>
            <p className="hint">We work out the cheapest combination for your party when you book.</p>
          </section>

          <section aria-labelledby="know-title" className="panel">
            <h2 id="know-title">Before you come</h2>
            <ul className="ticks">
              <li>It is 4 °C colder on the moor than in town. Hats and gloves, even in April.</li>
              <li>Use dipped headlights on Moor Lane for the last half mile, and switch your phone to <a href="#/sky">red light</a>: it keeps your night vision.</li>
              <li>The dome is 14 steps up. The 8-inch in the roll-off-roof shed has step-free access and a seated eyepiece.</li>
              <li>Cloudy evenings go ahead indoors. Your ticket is also valid for any other evening this season.</li>
            </ul>
          </section>

          <section aria-labelledby="mine-title" className="panel">
            <h2 id="mine-title">Your bookings</h2>
            {mine.length === 0 ? (
              <p className="empty">No bookings in this browser yet.</p>
            ) : (
              <ul className="mine">
                {mine.map((b) => (
                  <li key={b.ref}>
                    <span><strong>{b.ref}</strong> · {formatDate(new Date(`${b.session}T12:00:00Z`))} · {b.people} {b.people === 1 ? 'person' : 'people'}</span>
                    <button type="button" className="link-button" onClick={() => setBookings(cancelBooking(b.ref))}>Cancel {b.ref}</button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </aside>
      </div>
    </div>
  )
}
