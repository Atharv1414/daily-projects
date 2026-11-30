import { toneOf } from '../data/station.js'
import { Link } from '../lib/router.jsx'
import { minutesLeft, upNext } from '../lib/schedule.js'
import { DAY_NAMES, splitWeekMinute } from '../lib/time.js'

function left(minutes) {
  if (minutes < 60) return `${minutes} min left`
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return m ? `${h} hr ${m} min left` : `${h} hr left`
}

export function OnAirCard({ broadcast, minute, live }) {
  if (!broadcast) return <p className="onair onair--empty">Nothing scheduled at this time.</p>
  const { show } = broadcast
  return (
    <article className={`onair tone--${toneOf(show)}`} aria-live="polite" aria-atomic="true">
      <p className="onair__eyebrow">
        {live ? (
          <>
            <span className="onair__lamp" aria-hidden="true" /> On air now
          </>
        ) : (
          `Tuned to ${DAY_NAMES[broadcast.day]} ${broadcast.label}`
        )}
      </p>
      <h2 className="onair__title">
        <Link to={`/shows/${show.slug}`}>{show.name}</Link>
      </h2>
      <p className="onair__with">with {show.presenters.join(' & ')}</p>
      <p className="onair__blurb">{show.blurb}</p>
      <p className="onair__meta">
        <span>{broadcast.label}</span>
        {live && <span>{left(minutesLeft(broadcast, minute))}</span>}
        <span>{Math.round(show.speech * 100)}% talk</span>
      </p>
    </article>
  )
}

export function UpNext({ week, minute }) {
  const next = upNext(week, minute, 4)
  const today = splitWeekMinute(minute).day
  return (
    <section className="upnext" aria-labelledby="upnext-title">
      <h2 id="upnext-title" className="section-title">
        After that
      </h2>
      <ol className="upnext__list">
        {next.map((b) => (
          <li key={`${b.day}-${b.start}`} className={`upnext__item tone--${toneOf(b.show)}`}>
            <span className="upnext__time">
              {b.day !== today && `${DAY_NAMES[b.day].slice(0, 3)} `}
              {b.label.split('–')[0]}
            </span>
            <Link to={`/shows/${b.show.slug}`}>{b.show.name}</Link>
          </li>
        ))}
      </ol>
    </section>
  )
}
