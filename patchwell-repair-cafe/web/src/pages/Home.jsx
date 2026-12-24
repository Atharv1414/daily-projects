import { useEffect, useState } from 'react'
import { useApi } from '../api.js'
import CountUp from '../components/bits/CountUp.jsx'
import PullSlider from '../components/bits/PullSlider.jsx'
import Exploded from '../components/Exploded.jsx'
import { Buttons } from '../components/Odds.jsx'
import Status from '../components/Status.jsx'
import { SKILLS, clock, longDate, plural, shortDate } from '../lib/words.js'
import { Link } from '../router.jsx'

const still = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches !== false

function Hero({ next }) {
  const [open, setOpen] = useState(() => (still() ? 72 : 0))
  const [grabbed, setGrabbed] = useState(false)

  useEffect(() => {
    if (still()) return undefined
    const timer = setTimeout(() => setOpen((now) => (now === 0 ? 72 : now)), 500)
    return () => clearTimeout(timer)
  }, [])

  return (
    <section className="hero">
      <div className="hero__words">
        <h1>Before you bin it, bring it.</h1>
        <p className="lede">
          Every other Saturday, volunteers in Patchwell mend toasters, lamps, radios, chairs and jumpers, with their
          owners sitting beside them. It&rsquo;s free.
        </p>
        <p className="hero__actions">
          <Link className="button" to="/mend">Show us what&rsquo;s broken</Link>
          {next && (
            <span>
              Next session <strong>{longDate(next.date)}</strong>, {clock(next.opens)} to {clock(next.closes)}
            </span>
          )}
        </p>
      </div>
      <div className="hero__drawing">
        <Exploded item="toaster" open={open / 100} quick={grabbed} />
        <PullSlider
          value={open}
          onChange={setOpen}
          onGrab={() => setGrabbed(true)}
          onLetGo={() => setGrabbed(false)}
          label="Take the toaster apart"
          valueText={open === 0 ? 'In one piece' : `${open}% apart`}
          from="Together"
          to="Apart"
        />
      </div>
    </section>
  )
}

function Things({ items }) {
  const [opened, setOpened] = useState(null)
  return (
    <section className="things" aria-labelledby="things-title">
      <h2 id="things-title">Six things we know well</h2>
      <ul className="things__list">
        {items.map((item) => {
          const inTen = Math.max(1, Math.min(9, Math.round((item.fixed / Math.max(1, item.tried)) * 10)))
          return (
            <li key={item.id}>
              <Link
                to={`/mend?item=${item.id}`}
                className="thing"
                onPointerEnter={() => setOpened(item.id)}
                onPointerLeave={() => setOpened(null)}
                onFocus={() => setOpened(item.id)}
                onBlur={() => setOpened(null)}
              >
                <Exploded item={item.id} open={opened === item.id ? 0.55 : 0} />
                <span className="thing__name">{item.name}</span>
                <Buttons count={inTen} label={`About ${inTen} in 10 get mended`} />
              </Link>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function Sessions({ sessions }) {
  return (
    <section className="dates" aria-labelledby="dates-title">
      <h2 id="dates-title">Benches still free</h2>
      <p>One bench is half an hour with one person. Some volunteers do more than one thing, so a bench can count twice here.</p>
      <div className="scroll" tabIndex="0" role="region" aria-label="Table of free benches">
        <table>
          <thead>
            <tr>
              <th scope="col">Session</th>
              {Object.entries(SKILLS).map(([id, label]) => <th scope="col" key={id}>{label}</th>)}
            </tr>
          </thead>
          <tbody>
            {sessions.map((s) => (
              <tr key={s.date}>
                <th scope="row">{longDate(s.date)}</th>
                {Object.keys(SKILLS).map((id) => <td key={id}>{s.free[id] || 'Full'}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

/** The parts we mend least often, said out loud so nobody makes a wasted trip. */
function Hopeless({ items }) {
  const worst = items
    .flatMap((item) => item.parts.map((part) => ({ ...part, item })))
    .sort((a, b) => a.odds.chance - b.odds.chance)
    .slice(0, 3)
  return (
    <ul className="hopeless">
      {worst.map((part) => (
        <li key={`${part.item.id}-${part.id}`}>
          <Link to={`/mend?item=${part.item.id}&part=${part.id}`}>{part.item.name}: {part.name.toLowerCase()}</Link>
          <Buttons count={part.odds.out_of_ten} />
          <p>{part.mend}.</p>
        </li>
      ))}
    </ul>
  )
}

export default function Home() {
  const home = useApi('/home')
  const list = useApi('/items')
  const error = home.error ?? list.error
  const ready = home.data && list.data

  return (
    <>
      <Hero next={home.data?.sessions[0]} />
      {!ready && (
        <div className="page">
          <Status error={error} onRetry={() => { home.reload(); list.reload() }} />
        </div>
      )}
      {ready && (
        <>
          <Things items={list.data.items} />
          <section className="tally" aria-label="Our record">
            <p className="tally__big"><CountUp to={home.data.totals.fixed} /></p>
            <p className="tally__say">
              things mended since {shortDate(home.data.totals.since)}, out of {home.data.totals.tried.toLocaleString('en-GB')} people
              brought in. That kept about <strong>{(home.data.totals.kg_kept / 1000).toFixed(1)} tonnes</strong> out of the tip.
            </p>
          </section>
          <Sessions sessions={home.data.sessions} />
          <section className="straight" aria-labelledby="straight-title">
            <div>
              <h2 id="straight-title">What we usually can&rsquo;t mend</h2>
              <Hopeless items={list.data.items} />
            </div>
            <div>
              <h2>Please don&rsquo;t bring</h2>
              <dl>
                {home.data.not_today.map((n) => (
                  <div key={n.what}>
                    <dt>{n.what}</dt>
                    <dd>{n.why}</dd>
                  </div>
                ))}
              </dl>
            </div>
          </section>
          <section className="latest" aria-labelledby="latest-title">
            <h2 id="latest-title">From the last session</h2>
            <ul>
              {home.data.latest.map((entry) => (
                <li key={entry.id}>
                  <p>{entry.note}.</p>
                  <p className="latest__who">{entry.repairer}, {list.data.items.find((i) => i.id === entry.item)?.name.toLowerCase()}</p>
                </li>
              ))}
            </ul>
            <p><Link to="/ledger">Read all {plural(home.data.totals.tried, 'entry', 'entries')} in the ledger</Link></p>
          </section>
        </>
      )}
    </>
  )
}
