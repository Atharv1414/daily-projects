import { useResource } from '../api.js'
import CountUp from '../components/bits/CountUp.jsx'
import { Loading, Problem, usePageHeading } from '../components/Layout.jsx'
import { cropClass } from '../components/Packet.jsx'
import SeedDrawing from '../components/SeedDrawing.jsx'
import { inRange, MONTHS } from '../lib/months.js'
import { Link } from '../router.jsx'

function Cabinet({ varieties }) {
  return (
    <ul className="cabinet" aria-label="The seed cabinet: every variety we keep">
      {varieties.map((v) => (
        <li key={v.slug}>
          <Link to={`/seeds/${v.slug}`} className={`drawer ${cropClass(v.crop)}`}>
            <SeedDrawing look={v.look} name={v.slug} />
            <span className="drawer__label">{v.name}</span>
          </Link>
        </li>
      ))}
    </ul>
  )
}

function SowNow({ varieties, month }) {
  const groups = [
    ['On a windowsill', 'indoors'],
    ['Straight into the ground', 'outdoors'],
  ]
  return (
    <section className="now" aria-labelledby="now-title">
      <h2 id="now-title">Sow in {MONTHS[month - 1]}</h2>
      <div className="now__groups">
        {groups.map(([title, where]) => {
          const list = varieties.filter((v) => v.packets > 0 && inRange(v.sow[where], month))
          return (
            <div key={where}>
              <h3>{title}</h3>
              {list.length === 0 ? (
                <p>Nothing yet. The soil is too cold.</p>
              ) : (
                <ul>
                  {list.map((v) => (
                    <li key={v.slug}>
                      <SeedDrawing look={v.look} name={v.slug} />
                      <Link to={`/seeds/${v.slug}`}>{v.name}</Link>
                      <span>{v.crop}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )
        })}
      </div>
      <Link to={`/seeds?sow=${month}`} className="button">
        See everything for {MONTHS[month - 1]}
      </Link>
    </section>
  )
}

export default function Home() {
  const heading = usePageHeading('Haverseed Seed Library')
  const seeds = useResource('/varieties')
  const stats = useResource('/stats')
  const month = stats.data ? Number(stats.data.today.slice(5, 7)) : null
  const risky = seeds.data?.filter((v) => v.at_risk) ?? []
  const error = seeds.error ?? stats.error
  return (
    <main id="main" className="home">
      <div className="hero">
        <div className="hero__words">
          <h1 ref={heading} tabIndex={-1}>
            Borrow a bean. Bring back a handful.
          </h1>
          <p>
            Haverseed lends vegetable seed that no shop sells. Take a packet in spring, grow it, let a few plants go to
            seed, and return some in autumn for the next person.
          </p>
          <Link to="/seeds" className="button button--light">
            Choose your seed
          </Link>
        </div>
        {seeds.data ? <Cabinet varieties={seeds.data} /> : !error && <Loading label="Opening the drawers" />}
      </div>
      {error && (
        <Problem
          error={error}
          onRetry={() => {
            seeds.reload()
            stats.reload()
          }}
        />
      )}
      {seeds.data && month && <SowNow varieties={seeds.data} month={month} />}
      {stats.data && (
        <section className="figures" aria-label="The library in numbers">
          <p>
            <CountUp to={stats.data.packets} className="figures__n" /> packets in the cabinet
          </p>
          <p>
            <CountUp to={stats.data.gardens} className="figures__n" /> gardens have grown for us
          </p>
          <p>
            <CountUp to={stats.data.longest_line} className="figures__n" /> times one leek has been passed on
          </p>
        </section>
      )}
      {risky.length > 0 && (
        <section className="risk" aria-labelledby="risk-title">
          <div>
            <h2 id="risk-title">{risky.length} varieties need a grower</h2>
            <p>
              When the last packet goes and nobody has saved more, a variety is gone. If you have room for one row, make
              it one of these.
            </p>
            <Link to="/seeds?risk=1" className="button">
              Grow a rare one
            </Link>
          </div>
          <ul>
            {risky.map((v) => (
              <li key={v.slug}>
                <Link to={`/seeds/${v.slug}`}>{v.name}</Link>
                <span>{v.risks.join('. ')}.</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  )
}
