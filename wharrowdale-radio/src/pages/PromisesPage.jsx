import { Page } from '../components/Layout.jsx'
import { COMMITMENTS, GENRES } from '../data/shows.js'
import { WEEK } from '../data/station.js'
import { commitments } from '../lib/schedule.js'

const pct = (x) => `${Math.round(x * 100)}%`

function Meter({ check }) {
  const max = check.unit === 'hours' ? 168 : 1
  const fmt = check.unit === 'hours' ? (x) => `${Math.round(x)} hrs` : pct
  return (
    <li className={check.met ? 'meter meter--met' : 'meter meter--missed'}>
      <div className="meter__label">
        <span>{check.label}</span>
        <strong>{fmt(check.value)}</strong>
      </div>
      <svg className="meter__bar" viewBox="0 0 100 12" preserveAspectRatio="none" aria-hidden="true">
        <rect className="meter__track" x="0" y="2" width="100" height="8" rx="4" />
        <rect className="meter__fill" x="0" y="2" width={Math.min(100, (check.value / max) * 100)} height="8" rx="4" />
        <line className="meter__target" x1={(check.target / max) * 100} x2={(check.target / max) * 100} y1="0" y2="12" />
      </svg>
      <p className="meter__note">
        Licence asks for at least {fmt(check.target)}. {check.met ? 'Met this week.' : 'Missed this week.'}
      </p>
    </li>
  )
}

export default function PromisesPage() {
  const result = commitments(WEEK, COMMITMENTS)
  const genres = Object.entries(result.byGenre).sort((a, b) => b[1] - a[1])
  const top = genres[0][1]
  return (
    <Page title="Our promises" className="promises">
      {(heading) => (
        <>
          <header className="page-head">
            <h1 ref={heading} tabIndex={-1}>
              What we promise, and whether we kept it
            </h1>
            <p className="page-head__lede">
              Community radio licences come with “key commitments”. These figures are worked out from this week’s schedule, show by show, every time the page
              loads.
            </p>
          </header>
          <ul className="meters">
            {result.checks.map((c) => (
              <Meter key={c.id} check={c} />
            ))}
          </ul>
          <section aria-labelledby="genre-title" className="genres">
            <h2 id="genre-title" className="section-title">
              Where the hours go
            </h2>
            <table className="genretable">
              <caption className="visually-hidden">Hours a week by genre</caption>
              <thead>
                <tr>
                  <th scope="col">Genre</th>
                  <th scope="col">Hours a week</th>
                  <th scope="col" aria-hidden="true" />
                </tr>
              </thead>
              <tbody>
                {genres.map(([genre, minutes]) => (
                  <tr key={genre}>
                    <th scope="row">{GENRES[genre]}</th>
                    <td>{(minutes / 60).toFixed(0)}</td>
                    <td aria-hidden="true">
                      <span className="genretable__bar" style={{ '--share': minutes / top }} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      )}
    </Page>
  )
}
