import { Swatch } from '../components/Grain.jsx'
import { CATALOGUE as C } from '../lib/catalogue.js'
import { Link } from '../router.jsx'

const NOTES = {
  oak: 'Our default. Straight grain with the odd medullary ray, takes knocks well, and darkens to honey over a few years.',
  walnut: 'Chocolate brown with purple and grey streaks. Softer than oak, so better on an island than next to the sink.',
  iroko: 'Naturally oily and very stable around water, which is why boat builders like it. Starts yellow-brown, deepens fast.',
  beech: 'Pale, close-grained and the most affordable. Moves more with humidity, so we leave a little more expansion gap.',
}

export default function Timbers() {
  const hardest = Math.max(...Object.values(C.timbers).map((t) => t.janka))
  return (
    <div>
      <header className="page-head">
        <p className="eyebrow">Timber guide</p>
        <h1>Four timbers, all from certified forests</h1>
        <p className="lede">Prices are relative to European oak at the same size. Hardness is the Janka rating in pounds-force: higher resists dents better.</p>
      </header>
      <ul className="timbers">
        {Object.entries(C.timbers).map(([key, t]) => (
          <li key={key} className="timber">
            <Swatch timber={key} size={220} label={`${t.name} grain`} />
            <div>
              <h2>{t.name}</h2>
              <p>{NOTES[key]}</p>
              <dl className="timber__facts">
                <div>
                  <dt>Price vs oak</dt>
                  <dd>{t.percent}%</dd>
                </div>
                <div>
                  <dt>Hardness</dt>
                  <dd>
                    <meter min="0" max={hardest} value={t.janka} aria-label={`${t.name} hardness`} /> {t.janka.toLocaleString('en-GB')} lbf
                  </dd>
                </div>
                <div>
                  <dt>Source</dt>
                  <dd>{t.origin}</dd>
                </div>
              </dl>
              <Link to={`/design?shape=l&runs=3200x620,2100x620&timber=${key}&t=40&edge=square&finish=oil&cut=sink-inset.0.1300&pc=S11+8YA`}>
                Draw a worktop in {t.name.toLowerCase()}
              </Link>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}
