import CountUp from '../components/bits/CountUp.jsx'
import PostcodeForm from '../components/PostcodeForm.jsx'
import TownMap from '../components/TownMap.jsx'
import { useApi } from '../lib/api.js'
import { percent, STATUS_LABEL } from '../lib/format.js'
import { Link } from '../lib/router.jsx'

function Figures({ town }) {
  const share = Math.round((town.pledged / town.premises) * 100)
  return (
    <dl className="figures">
      <div className="figure">
        <dt>Households and businesses pledged</dt>
        <dd>
          <CountUp to={town.pledged} separator="," duration={1.4} />
        </dd>
      </div>
      <div className="figure">
        <dt>Of the town's {town.premises.toLocaleString('en-GB')} premises</dt>
        <dd>
          <CountUp to={share} suffix="%" duration={1.4} />
        </dd>
      </div>
      <div className="figure">
        <dt>Areas live or confirmed</dt>
        <dd>
          <CountUp to={town.live + town.confirmed} duration={1.4} /> <span className="figure__of">of {town.areas}</span>
        </dd>
      </div>
    </dl>
  )
}

/** How far an area is from building: the shortfall on each line, as a share of that line. */
function gap(area) {
  return area.pledges_still_needed / area.premises + area.value_still_needed_pence / area.build_cost_pence
}

export default function Home() {
  const { data: town, error } = useApi('/town')
  const gathering = town?.areas_detail
    .filter((a) => a.status === 'gathering')
    .sort((a, b) => gap(a) - gap(b))
  return (
    <>
      <section className="hero" aria-labelledby="hero-title">
        <div className="hero__copy">
          <p className="eyebrow">Community full fibre for Brindlecombe</p>
          <h1 id="hero-title" tabIndex={-1}>
            Your street decides when the fibre comes.
          </h1>
          <p className="lede">
            We build one street cabinet at a time. Each of the town's eight areas is dug as soon as 35% of its homes and
            businesses have pledged to take a service and the pledges cover half the cost. Pledging is free and you can
            withdraw at any time before the build.
          </p>
          <PostcodeForm />
        </div>
        <div className="hero__map">{town ? <TownMap areas={town.areas_detail} /> : <div className="townmap townmap--loading" />}</div>
      </section>

      {error && (
        <p className="notice notice--error" role="alert">
          {error.message}
        </p>
      )}
      {town && (
        <>
          <section className="band" aria-labelledby="progress-title">
            <h2 id="progress-title">Where the town has got to</h2>
            <Figures town={town} />
          </section>
          <section className="band" aria-labelledby="close-title">
            <h2 id="close-title">Closest to the line</h2>
            <p className="band__intro">Areas still gathering pledges, nearest to their build first.</p>
            <ol className="league">
              {gathering.map((a) => (
                <li key={a.code} className="league__row">
                  <Link to={`/areas/${a.code}`} className="league__name">
                    {a.name}
                  </Link>
                  <span className="league__status">{STATUS_LABEL[a.status]}</span>
                  <span className="league__take">{percent(a.take_up)} pledged</span>
                  <span className="league__need">
                    {a.take_up_met
                      ? a.funding_met
                        ? 'Ready to build'
                        : 'Enough people; funding still short'
                      : `${a.pledges_still_needed} more ${a.pledges_still_needed === 1 ? 'pledge' : 'pledges'} needed`}
                  </span>
                </li>
              ))}
            </ol>
          </section>
        </>
      )}
    </>
  )
}
