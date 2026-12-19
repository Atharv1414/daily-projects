import Meter from '../components/Meter.jsx'
import StreetRibbons from '../components/StreetRibbons.jsx'
import TownMap from '../components/TownMap.jsx'
import { useApi } from '../lib/api.js'
import { RULES } from '../lib/businessCase.js'
import { monthName, pounds, STATUS_LABEL } from '../lib/format.js'
import { Link } from '../lib/router.jsx'

export default function Area({ code }) {
  const { data: area, error, loading } = useApi(`/areas/${encodeURIComponent(code)}`)
  const town = useApi('/town')
  if (loading) return <p className="loading">Loading the area…</p>
  if (error)
    return (
      <div className="page-head">
        <h1 tabIndex={-1}>We could not find that area</h1>
        <p className="notice notice--error" role="alert">
          {error.message}
        </p>
        <Link to="/">Back to the town map</Link>
      </div>
    )
  return (
    <article className="area">
      <header className="page-head area__head">
        <p className="eyebrow">
          Build area {area.code} · {area.rural ? 'rural' : 'town'}
        </p>
        <h1 tabIndex={-1}>{area.name}</h1>
        <p className="lede">{area.blurb}</p>
        <p className={`chip chip--${area.status}`}>
          {STATUS_LABEL[area.status]}
          {area.status === 'confirmed' && `: digging from ${monthName(area.build_month)}`}
        </p>
      </header>

      <section className="area__case" aria-labelledby="case-title">
        <h2 id="case-title">The two lines</h2>
        <div className="area__meters">
          <Meter
            label="Premises pledged"
            value={area.take_up}
            threshold={RULES.take_up_threshold}
            max={0.7}
            detail={
              area.take_up_met
                ? `${area.pledged} of ${area.premises}: enough neighbours.`
                : `${area.pledged} of ${area.premises}: ${area.pledges_still_needed} more needed.`
            }
          />
          <Meter
            label="Build cost covered"
            value={area.funding}
            threshold={RULES.funding_threshold}
            max={1.2}
            detail={
              area.funding_met
                ? `${pounds(area.pledged_value_pence)} pledged towards ${pounds(area.build_cost_pence)}.`
                : `${pounds(area.pledged_value_pence)} of the ${pounds(Math.ceil(area.build_cost_pence / 2))} needed.`
            }
          />
        </div>
        <p className="area__how">
          A pledge counts for its voucher (rural premises only) plus 24 months of margin on the plan chosen. The co-op's
          community share offer and loan pay the other half of the {pounds(area.build_cost_pence)} build.
        </p>
      </section>

      <div className="area__layout">
        <section aria-labelledby="streets-title">
          <h2 id="streets-title">Street by street</h2>
          <p className="band__intro">Each block is one address. Lit blocks have pledged; ranked by share pledged.</p>
          <StreetRibbons streets={area.streets} />
        </section>
        {town.data && (
          <aside className="area__map" aria-label="Where this area is">
            <TownMap areas={town.data.areas_detail} highlight={area.code} streets={area.streets} compact />
          </aside>
        )}
      </div>
      {area.status === 'gathering' && (
        <p className="area__cta">
          <Link to="/check" className="button button--strand">
            Pledge for your address
          </Link>
        </p>
      )}
    </article>
  )
}
