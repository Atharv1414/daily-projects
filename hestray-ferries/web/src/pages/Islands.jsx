import { Link } from '../lib/router.jsx'

const PLACES = [
  {
    code: 'KIL', name: 'Kilvarra', line: 'Where the road stops',
    text: 'The ticket hut opens an hour before the first boat and sells tea in proper cups. If you come by train, the walk from the station takes twenty minutes and is downhill.',
    facts: ['Free parking behind the net store', 'Toilets, and a shower for cyclists', 'Last petrol for the price you are used to'],
    go: ['KIL', 'HES', 'Sailings from Kilvarra'],
  },
  {
    code: 'HES', name: 'Hestray', line: 'Four hundred people and one pub',
    text: 'One road goes round the island and takes an hour by bicycle, or a day if you stop for the beaches. The shop shuts at one on Wednesdays. The pub does not.',
    facts: ['Camping behind the school: ask at the shop', 'The seal beach is best two hours after low water', 'Bring cash for the egg boxes'],
    go: ['HES', 'HSK', 'Sailings from Hestray'],
  },
  {
    code: 'HSK', name: 'Outer Hesk', line: 'The end of the line',
    text: 'Puffins from April to July, and nineteen people all year. There is no shop, so bring what you will eat. If the evening boat is cancelled, somebody will put you up, and they will be pleased to.',
    facts: ['No petrol, no cash machine', 'One phone signal, at the chapel', 'Keep dogs on a lead near the cliffs'],
    go: ['HSK', 'KIL', 'Sailings home from Outer Hesk'],
  },
]

function RouteMap() {
  return (
    <svg className="map" viewBox="0 0 1000 420" role="img" aria-labelledby="map-title">
      <title id="map-title">The route: from Kilvarra on the mainland in the east, west to Hestray, then north-west to Outer Hesk.</title>
      <path className="map__land" d="M1000 0H842c-22 40 14 74-10 110s-54 46-40 88 44 40 30 84-62 58-42 138h220z" />
      <path className="map__land" d="M402 214c40-34 96-30 128-4s44 66 18 98-40 62-92 60-96-34-102-76 14-50 48-78z" />
      <path className="map__land" d="M112 74c30-24 70-14 84 10s-4 50-34 58-66-4-72-28 4-26 22-40z" />
      <path className="map__water" d="M600 90q14-12 28 0t28 0M640 128q14-12 28 0t28 0M270 262q14-12 28 0t28 0M90 300q14-12 28 0t28 0M300 60q14-12 28 0t28 0" />
      <path className="map__route" d="M796 212C730 180 650 206 556 250" />
      <path className="map__route" d="M376 226C320 150 262 128 196 112" />
      {[[796, 212], [556, 250], [376, 226], [196, 112]].map(([x, y]) => <circle key={x} className="map__pier" cx={x} cy={y} r="9" />)}
      <text className="map__ashore" x="848" y="222">Kilvarra</text>
      <text className="map__ashore" x="400" y="300">Hestray</text>
      <text x="96" y="186">Outer Hesk</text>
      <text className="map__small" x="648" y="176">40 min</text>
      <text className="map__small" x="296" y="128">35 min</text>
    </svg>
  )
}

export function Islands() {
  return (
    <div className="page wrap">
      <h1 tabIndex={-1}>The islands</h1>
      <p className="lead">Two islands, a mainland pier and sixteen miles of water that is calmer than it looks.</p>
      <RouteMap />
      <div className="places">
        {PLACES.map((place) => (
          <section key={place.code} className="place" aria-labelledby={`place-${place.code}`}>
            <div className="place__head">
              <h2 id={`place-${place.code}`}>{place.name}</h2>
              <p>{place.line}</p>
            </div>
            <div>
              <p>{place.text}</p>
              <ul>{place.facts.map((f) => <li key={f}>{f}</li>)}</ul>
              <Link to={`/sailings?from=${place.go[0]}&to=${place.go[1]}`}>{place.go[2]}</Link>
            </div>
          </section>
        ))}
      </div>
    </div>
  )
}
