import { Page } from '../components/Layout.jsx'
import SaveButton from '../components/SaveButton.jsx'
import { GENRES, SHOWS } from '../data/shows.js'
import { SHOWS_BY_SLUG, WEEK, toneOf } from '../data/station.js'
import { Link, useRouter } from '../lib/router.jsx'
import { DAY_NAMES, toTuneParam } from '../lib/time.js'

/** "Monday to Friday 06:00–09:00" rather than five separate lines. */
export function describeSlots(show) {
  const broadcasts = WEEK.filter((b) => b.show === show)
  const byLabel = new Map()
  for (const b of broadcasts) byLabel.set(b.label, [...(byLabel.get(b.label) ?? []), b.day])
  return [...byLabel.entries()].map(([label, days]) => {
    const weekdays = ['mon', 'tue', 'wed', 'thu', 'fri']
    const when = weekdays.every((d) => days.includes(d)) && days.length === 5 ? 'Monday to Friday' : days.map((d) => DAY_NAMES[d]).join(', ')
    return `${when}, ${label}`
  })
}

export function ShowsPage({ myWeek }) {
  const { query, setQuery } = useRouter()
  const q = query.get('q') ?? ''
  const needle = q.trim().toLowerCase()
  const matches = SHOWS.filter((s) => !needle || `${s.name} ${s.presenters.join(' ')} ${GENRES[s.genre]} ${s.blurb}`.toLowerCase().includes(needle))
  return (
    <Page title="Shows" className="shows">
      {(heading) => (
        <>
          <header className="page-head">
            <h1 ref={heading} tabIndex={-1}>
              Shows and presenters
            </h1>
            <p className="page-head__lede">{SHOWS.length} programmes, made by volunteers. Every one of them started with someone turning up to a training night.</p>
          </header>
          <div className="search">
            <label htmlFor="show-search">Search shows, presenters and genres</label>
            <input id="show-search" type="search" value={q} onChange={(e) => setQuery({ q: e.target.value })} placeholder="e.g. folk, Marcia, football" />
            <p className="search__count" aria-live="polite">
              {needle ? `${matches.length} of ${SHOWS.length} shows match “${q.trim()}”` : `${SHOWS.length} shows`}
            </p>
          </div>
          {matches.length === 0 ? (
            <p className="empty">
              Nothing matches that. Try a presenter’s first name, or a genre like <button type="button" className="linkish" onClick={() => setQuery({ q: 'jazz' })}>jazz</button>.
            </p>
          ) : (
            <ul className="showcards">
              {matches.map((show) => (
                <li key={show.slug} className={`showcard tone--${toneOf(show)}`}>
                  <p className="showcard__genre">{GENRES[show.genre]}</p>
                  <h2 className="showcard__name">
                    <Link to={`/shows/${show.slug}`}>{show.name}</Link>
                  </h2>
                  <p className="showcard__with">{show.presenters.join(' & ')}</p>
                  <p className="showcard__when">{describeSlots(show)[0]}</p>
                  <SaveButton show={show} myWeek={myWeek} compact />
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </Page>
  )
}

export function ShowPage({ slug, myWeek }) {
  const show = SHOWS_BY_SLUG[slug]
  if (!show) return <NotFoundPage what={`a show called “${slug}”`} />
  const first = WEEK.find((b) => b.show === show)
  return (
    <Page title={show.name} className={`show tone--${toneOf(show)}`}>
      {(heading) => (
        <>
          <p className="crumbs">
            <Link to="/shows">All shows</Link> / {GENRES[show.genre]}
          </p>
          <header className="show__head">
            <h1 ref={heading} tabIndex={-1}>
              {show.name}
            </h1>
            <p className="show__with">with {show.presenters.join(' & ')}</p>
          </header>
          <div className="show__grid">
            <div>
              <p className="show__blurb">{show.blurb}</p>
              <h2 className="section-title">When it’s on</h2>
              <ul className="show__slots">
                {describeSlots(show).map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
              <div className="show__actions">
                <SaveButton show={show} myWeek={myWeek} />
                <Link className="button button--quiet" to={`/?tune=${toTuneParam(first.start)}`}>
                  Find it on the dial
                </Link>
              </div>
            </div>
            <aside className="show__facts" aria-label="Programme facts">
              <dl>
                <div>
                  <dt>Talk</dt>
                  <dd>{Math.round(show.speech * 100)}%</dd>
                </div>
                <div>
                  <dt>Music from the valley</dt>
                  <dd>{Math.round(show.local * 100)}%</dd>
                </div>
                <div>
                  <dt>Hours a week</dt>
                  <dd>{WEEK.filter((b) => b.show === show).reduce((sum, b) => sum + (b.end - b.start), 0) / 60}</dd>
                </div>
              </dl>
            </aside>
          </div>
          <section className="archive" aria-labelledby="archive-title">
            <h2 id="archive-title" className="section-title">
              Recent playlists
            </h2>
            {show.episodes?.length ? (
              show.episodes.map((episode) => (
                <details key={episode.date} className="episode">
                  <summary>
                    <time dateTime={episode.date}>{new Date(`${episode.date}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', timeZone: 'UTC' })}</time>
                    <span>{episode.title}</span>
                    <span className="episode__count">{episode.tracks.length} tracks</span>
                  </summary>
                  <ol>
                    {episode.tracks.map(([artist, title]) => (
                      <li key={`${artist}-${title}`}>
                        <span className="episode__artist">{artist}</span> <span className="episode__title">{title}</span>
                      </li>
                    ))}
                  </ol>
                </details>
              ))
            ) : (
              <p className="empty">This show doesn’t publish playlists yet. Ask {show.presenters[0]} on air.</p>
            )}
          </section>
        </>
      )}
    </Page>
  )
}

export function NotFoundPage({ what = 'that page' }) {
  return (
    <Page title="Not found">
      {(heading) => (
        <section className="notfound">
          <h1 ref={heading} tabIndex={-1}>
            Static on this frequency
          </h1>
          <p>We couldn’t find {what}. It may have moved, or the address might have a typo.</p>
          <p>
            <Link to="/">Back to the dial</Link> or <Link to="/shows">browse every show</Link>.
          </p>
        </section>
      )}
    </Page>
  )
}
