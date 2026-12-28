import { Emblem } from '../components/DanceFloor.jsx'
import Meter from '../components/Meter.jsx'
import { DANCES } from '../dance/dances.js'
import { perform } from '../dance/perform.js'
import { Link, setSearchParam, useSearchParam } from '../lib/router.jsx'

const FILTERS = {
  first: { label: 'Good for beginners', test: (d) => d.ease >= 4 },
  puff: { label: 'Out of breath', test: (d) => d.energy >= 4 },
  mix: { label: 'Meet everybody', test: (d) => ['rivers', 'magpie', 'barley'].includes(d.id) },
}

export default function Dances() {
  const wanted = useSearchParam('for')
  const filter = Object.hasOwn(FILTERS, wanted ?? '') ? wanted : null
  const list = filter ? DANCES.filter(FILTERS[filter].test) : DANCES
  return (
    <div className="page">
      <header className="page__head">
        <h1>Seven dances</h1>
        <p>We only carry seven, and we know every way each of them can go wrong. Pick one to watch it from above.</p>
      </header>
      <div className="choices" role="group" aria-label="Show dances that are">
        <button type="button" aria-pressed={!filter} onClick={() => setSearchParam('for', null)}>
          All of them
        </button>
        {Object.entries(FILTERS).map(([key, { label }]) => (
          <button key={key} type="button" aria-pressed={filter === key} onClick={() => setSearchParam('for', key)}>
            {label}
          </button>
        ))}
      </div>
      <p className="visually-hidden" role="status">
        {list.length} dances
      </p>
      <ul className="repertoire">
        {list.map((dance) => (
          <li key={dance.id}>
            <Emblem dance={dance} />
            <div>
              <h2>
                <Link to={`/dances/${dance.id}`}>{dance.name}</Link>
              </h2>
              <p className="repertoire__shape">
                {dance.shape}, {dance.open ? 'as many as the floor holds' : `${perform(dance).ids.length} people to a set`}
              </p>
              <p>{dance.blurb}</p>
              <dl className="meters">
                <Meter label="Puff" value={dance.energy} low="a stroll" high="a sprint" />
                <Meter label="Easy to pick up" value={dance.ease} low="tricky" high="very easy" />
              </dl>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}
