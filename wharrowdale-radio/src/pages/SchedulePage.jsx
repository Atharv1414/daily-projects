import DayWheel from '../components/DayWheel.jsx'
import { Page } from '../components/Layout.jsx'
import SaveButton from '../components/SaveButton.jsx'
import { GENRES } from '../data/shows.js'
import { WEEK, toneOf } from '../data/station.js'
import { useStationClock } from '../lib/hooks.js'
import { Link, useRouter } from '../lib/router.jsx'
import { byDay, filterByGenres } from '../lib/schedule.js'
import { DAYS, DAY_NAMES, MINUTES_PER_DAY, splitWeekMinute } from '../lib/time.js'

function GenreFilter({ selected, onChange }) {
  const toggle = (genre) => onChange(selected.includes(genre) ? selected.filter((g) => g !== genre) : [...selected, genre])
  return (
    <fieldset className="filter">
      <legend>Only show</legend>
      <div className="filter__chips">
        {Object.entries(GENRES).map(([id, label]) => (
          <label key={id} className="chip">
            <input type="checkbox" checked={selected.includes(id)} onChange={() => toggle(id)} />
            <span>{label}</span>
          </label>
        ))}
      </div>
      {selected.length > 0 && (
        <button type="button" className="button button--quiet" onClick={() => onChange([])}>
          Clear filters
        </button>
      )}
    </fieldset>
  )
}

function BroadcastList({ broadcasts, myWeek, nowStart }) {
  if (broadcasts.length === 0) {
    return <p className="empty">Nothing in this genre on this day. Try another day, or clear the filters.</p>
  }
  return (
    <ol className="listing">
      {broadcasts.map((b) => (
        <li key={b.start} className={`listing__item tone--${toneOf(b.show)}`} aria-current={b.start === nowStart ? 'time' : undefined}>
          <span className="listing__time">{b.label}</span>
          <div className="listing__body">
            <Link to={`/shows/${b.show.slug}`} className="listing__name">
              {b.show.name}
            </Link>
            <span className="listing__with">{b.show.presenters.join(' & ')}</span>
            {b.start === nowStart && <span className="badge">On now</span>}
          </div>
          <SaveButton show={b.show} myWeek={myWeek} compact />
        </li>
      ))}
    </ol>
  )
}

function WeekGrid({ week }) {
  const days = byDay(week)
  return (
    <div className="weekgrid">
      {DAYS.map((day, i) => (
        <section key={day} className="weekgrid__day" aria-labelledby={`wg-${day}`}>
          <h2 id={`wg-${day}`} className="weekgrid__dayname">
            {DAY_NAMES[day]}
          </h2>
          <ul className="weekgrid__track">
            {days[day].map((b) => (
              <li
                key={b.start}
                className={`weekgrid__slot tone--${toneOf(b.show)}`}
                style={{ '--from': (b.start - i * MINUTES_PER_DAY) / MINUTES_PER_DAY, '--len': (b.end - b.start) / MINUTES_PER_DAY }}
              >
                <Link to={`/shows/${b.show.slug}`}>
                  <span className="weekgrid__time">{b.label}</span> {b.show.name}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}

export default function SchedulePage({ myWeek }) {
  const now = useStationClock()
  const { query, setQuery } = useRouter()
  const today = splitWeekMinute(now).day
  const day = DAYS.includes(query.get('day')) ? query.get('day') : today
  const view = query.get('view') === 'week' ? 'week' : 'day'
  const genres = (query.get('genre') ?? '').split(',').filter((g) => g in GENRES)
  const filtered = filterByGenres(WEEK, genres)
  const dayBroadcasts = byDay(WEEK)[day]
  const nowBroadcast = WEEK.find((b) => b.start <= now && now < b.end)

  return (
    <Page title="Schedule" className="schedule">
      {(heading) => (
        <>
          <header className="page-head">
            <h1 ref={heading} tabIndex={-1}>
              Schedule
            </h1>
            <p className="page-head__lede">All times are UK time. Overnight, the station plays from its own record library.</p>
          </header>

          <div className="schedule__controls">
            <div className="segmented" role="group" aria-label="View">
              <button type="button" aria-pressed={view === 'day'} onClick={() => setQuery({ view: null })}>
                One day
              </button>
              <button type="button" aria-pressed={view === 'week'} onClick={() => setQuery({ view: 'week' })}>
                Whole week
              </button>
            </div>
            <GenreFilter selected={genres} onChange={(next) => setQuery({ genre: next })} />
          </div>

          {view === 'day' ? (
            <>
              <nav className="daytabs" aria-label="Day">
                {DAYS.map((d) => (
                  <Link key={d} to={`/schedule?${new URLSearchParams({ ...Object.fromEntries(query), day: d })}`} aria-current={d === day ? 'true' : undefined}>
                    <span className="daytabs__short">{DAY_NAMES[d].slice(0, 3)}</span>
                    <span className="daytabs__long">{DAY_NAMES[d]}</span>
                    {d === today && <span className="visually-hidden"> (today)</span>}
                  </Link>
                ))}
              </nav>
              <div className="schedule__day">
                <DayWheel
                  broadcasts={dayBroadcasts}
                  dayStart={DAYS.indexOf(day) * MINUTES_PER_DAY}
                  nowMinuteOfDay={day === today ? splitWeekMinute(now).minuteOfDay : null}
                  label={`${DAY_NAMES[day]} on air: ${dayBroadcasts.map((b) => `${b.label} ${b.show.name}`).join('; ')}`}
                />
                <div>
                  <h2 className="section-title">{DAY_NAMES[day]}</h2>
                  <BroadcastList broadcasts={filterByGenres(dayBroadcasts, genres)} myWeek={myWeek} nowStart={nowBroadcast?.start} />
                </div>
              </div>
            </>
          ) : filtered.length === 0 ? (
            <p className="empty">No shows match those filters.</p>
          ) : (
            <WeekGrid week={filtered} />
          )}
        </>
      )}
    </Page>
  )
}
