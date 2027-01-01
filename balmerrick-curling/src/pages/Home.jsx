import { useMemo } from 'react'
import { sessions, shortDate, today } from '../club/sessions.js'
import { table } from '../club/league.js'
import Bench from '../components/Bench.jsx'
import CountUp from '../components/bits/CountUp.jsx'
import { readShot, writeShot } from '../ice/shot.js'
import { situation } from '../ice/situations.js'
import { Link, useRouter } from '../lib/router.jsx'

const FACTS = [
  [20, 'kg', 'The weight of one stone. You never lift it. You slide it.'],
  [28, 'm', 'From letting go to the middle of the rings.'],
  [27, 's', 'How long a good one takes to get there. Plenty of time to worry.'],
]

export default function Home() {
  const { params, go } = useRouter()
  const set = situation('last-rock')
  const shot = useMemo(() => readShot(params, { broom: 0, speed: 2.1, turn: 'in', sweep: 0 }), [params])
  const next = sessions(today(), 3)
  const top = table().slice(0, 3)
  return (
    <>
      <section className="hero">
        <Bench set={set} shot={shot} onShot={(s) => go(writeShot(s), { replace: true })}>
          <h1>You have the last stone</h1>
          <p className="lead">{set.brief}</p>
          <p>Choose where to aim and how hard, then let go. It will bend on its way.</p>
        </Bench>
      </section>

      <section className="try-band">
        <div className="try-band__words">
          <h2>It is better on real ice</h2>
          <p>Two hours, a coach for every four people, and everything you need except warm trousers. Most people score by the end of the first hour. Nobody has to crouch: you can throw standing up or from a wheelchair.</p>
          <Link to="/try" className="button button--solid">See all sessions</Link>
        </div>
        <ul className="try-band__dates">
          {next.map((s) => (
            <li key={s.date}>
              <Link to={`/try?date=${s.date}`}>
                <strong>{shortDate(s.date)}</strong><span>{s.time}</span><span>{s.left === 0 ? 'Full' : `${s.left} places left`}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section className="facts" aria-label="Curling in three numbers">
        {FACTS.map(([n, unit, text]) => (
          <p key={text}><span className="facts__n"><CountUp to={n} /> {unit}</span>{text}</p>
        ))}
      </section>

      <section className="pair">
        <div>
          <h2>Six shots to make</h2>
          <p>Six ends, one stone left in each. Work them out yourself, or ask the skip to show you every possible throw at once.</p>
          <Link to="/play?s=the-double">Start with the hard one</Link>
        </div>
        <div>
          <h2>Top of the Tuesday league</h2>
          <ol className="podium">
            {top.map((t) => <li key={t.id}><Link to={`/league?team=${t.id}`}>{t.name}</Link><span>{t.points} points</span></li>)}
          </ol>
        </div>
      </section>
    </>
  )
}
