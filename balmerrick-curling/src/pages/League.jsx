import { FIXTURES, GAMES, table, TEAMS, total } from '../club/league.js'
import { longDate, today } from '../club/sessions.js'
import Scoreboard from '../components/Scoreboard.jsx'
import { Link, useRouter } from '../lib/router.jsx'

const percent = (part, whole) => (whole === 0 ? 'none yet' : `${Math.round((part / whole) * 100)}%`)

export default function League() {
  const { params } = useRouter()
  const team = TEAMS[params.get('team')] ? params.get('team') : null
  const rows = table()
  const games = GAMES.filter((g) => !team || g.a === team || g.b === team).toReversed()
  const shown = team ? rows.find((r) => r.id === team) : null
  const coming = FIXTURES.filter((f) => f.date >= today()).map((f) => ({ ...f, games: f.games.filter((g) => !team || g.includes(team)) }))
  return (
    <div className="league">
      <h1>Tuesday league</h1>
      <p className="lead">Six teams, eight ends, and soup afterwards. Level on points? The team that has won more ends goes first.</p>
      <div className="league__table" role="region" aria-label="League table" tabIndex={0}>
        <table>
          <thead>
            <tr><th scope="col">Team</th><th scope="col">Played</th><th scope="col">Won</th><th scope="col">Drawn</th><th scope="col">Lost</th><th scope="col">Ends won</th><th scope="col">Shots</th><th scope="col">Points</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className={r.id === team ? 'is-chosen' : undefined}>
                <th scope="row"><Link to={`/league?team=${r.id}`} aria-current={undefined}>{r.name}</Link></th>
                <td>{r.played}</td><td>{r.won}</td><td>{r.drawn}</td><td>{r.lost}</td><td>{r.ends}</td><td>{r.shots}–{r.against}</td><td><strong>{r.points}</strong></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {shown && (
        <section className="form-guide" aria-label={`How ${shown.name} play`}>
          <h2>Team {shown.name}</h2>
          <p><strong>{percent(shown.twos, shown.hammerEnds)}</strong> of ends with the last stone ended in two or more. That is what the last stone is for.</p>
          <p><strong>{shown.steals}</strong> {shown.steals === 1 ? 'end' : 'ends'} stolen: scored without the last stone.</p>
          <Link to="/league">Show every team</Link>
        </section>
      )}

      <section>
        <h2>{shown ? 'Their results' : 'Results'}</h2>
        <p className="league__how">How to read the board: the middle row is the score. The number hanging beside it is the <em>end</em> in which a team reached it. So a 3 hanging over 5 means “five points after end three”.</p>
        <div className="boards">
          {games.map((g) => (
            <article key={`${g.date}${g.a}`}>
              <h3>{TEAMS[g.a]} {total(g, 'a')}, {TEAMS[g.b]} {total(g, 'b')}</h3>
              <p>{longDate(g.date)}</p>
              <Scoreboard game={g} />
            </article>
          ))}
        </div>
      </section>

      <section>
        <h2>Next up</h2>
        {coming.length === 0 && <p>The season’s fixtures are finished. New ones go up in October.</p>}
        <ul className="fixtures">
          {coming.map((f) => <li key={f.date}><strong>{longDate(f.date)}</strong>{f.games.map(([a, b]) => <span key={a + b}>{TEAMS[a]} and {TEAMS[b]}</span>)}</li>)}
        </ul>
      </section>
    </div>
  )
}
