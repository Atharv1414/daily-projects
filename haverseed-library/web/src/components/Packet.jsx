import { MONTHS } from '../lib/months.js'
import { Link } from '../router.jsx'
import BasketButton from './BasketButton.jsx'
import SeedDrawing from './SeedDrawing.jsx'

export const cropClass = (crop) => `crop-${crop.toLowerCase().replace(/\s+/g, '-')}`

const short = (range) => (range ? range.map((m) => MONTHS[m - 1].slice(0, 3)).join('–') : null)

export default function Packet({ variety }) {
  const sow = [
    ['Indoors', short(variety.sow.indoors)],
    ['Outside', short(variety.sow.outdoors)],
  ].filter(([, when]) => when)
  return (
    <article className={`packet ${cropClass(variety.crop)}`}>
      <div className="packet__front">
        <p className="packet__crop">{variety.crop}</p>
        <SeedDrawing look={variety.look} name={variety.slug} />
        <h2 className="packet__name">
          <Link to={`/seeds/${variety.slug}`}>{variety.name}</Link>
        </h2>
      </div>
      <div className="packet__back">
        <p>{variety.blurb}</p>
        <dl className="packet__facts">
          {sow.map(([where, when]) => (
            <div key={where}>
              <dt>{where}</dt>
              <dd>{when}</dd>
            </div>
          ))}
          <div>
            <dt>Packets</dt>
            <dd>{variety.packets}</dd>
          </div>
        </dl>
        {variety.at_risk && <p className="packet__risk">Needs growers</p>}
        <BasketButton variety={variety} />
      </div>
    </article>
  )
}
