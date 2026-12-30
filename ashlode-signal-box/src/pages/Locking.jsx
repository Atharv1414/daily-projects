import { HELD_BY_LOCK, LEVERS, NEEDS } from '../box/levers.js'
import { ALL_BACK, encodeFrame, flip, plan } from '../box/locking.js'
import { Link } from '../lib/router.jsx'

const KINDS = { distant: 'Yellow: distant', stop: 'Red: stop signal', points: 'Black: points', lock: 'Blue: lock', gates: 'Brown: gates', spare: 'White: spare' }
const frameFor = (n) => encodeFrame(plan(ALL_BACK, [n]).reduce(flip, ALL_BACK))
const chips = (numbers) => (numbers?.length ? numbers.map((n) => <span key={n} className={`chip chip--${LEVERS[n - 1].kind}`}>{n}</span>) : <span className="none">none</span>)

export default function Locking() {
  return (
    <section className="page page--wide">
      <h1>What every lever needs</h1>
      <p className="lead">
        Read a row like this: before lever 2 will come, 5 and 14 must be pulled, and 3, 6, 7 and 9 must be back. It works in
        reverse too. While 2 is pulled, none of those can be touched.
      </p>
      <div className="table" role="region" aria-label="Locking table" tabIndex={0}>
        <table>
          <thead>
            <tr><th scope="col">Lever</th><th scope="col">Works</th><th scope="col">Must be pulled</th><th scope="col">Must be back</th><th scope="col">Try it</th></tr>
          </thead>
          <tbody>
            {LEVERS.map(({ n, name, kind }) => (
              <tr key={n}>
                <th scope="row"><span className={`chip chip--${kind}`}>{n}</span></th>
                <td><b>{name}</b><br /><small>{KINDS[kind]}</small></td>
                <td>{chips(NEEDS[n]?.pulled)}</td>
                <td>{chips(NEEDS[n]?.back ?? (HELD_BY_LOCK[n] ? [HELD_BY_LOCK[n]] : []))}</td>
                <td><Link to={`/?frame=${frameFor(n)}`}>Show it<span className="visually-hidden"> with lever {n} pulled</span></Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="columns">
        <div>
          <h2>Three rules make the table</h2>
          <p>A signal cannot clear until the whole road ahead is set and bolted. While it is clear, nothing on that road can move. Two signals that could bring trains together can never both be clear.</p>
        </div>
        <div>
          <h2>What the trains add</h2>
          <p>Steel bars know where the levers are, but not where the trains are. So a train standing on the junction holds the bolts and the gates itself, a used signal must be put back before it is used again, and only one train at a time may carry the brass staff for the branch.</p>
        </div>
        <div>
          <h2>How we know it is right</h2>
          <p>The site’s tests visit every position the frame can reach and look for two signals that should never be clear together. Then they let a random signalman loose for hours of traffic, and check that no train ever meets another.</p>
        </div>
      </div>
    </section>
  )
}
