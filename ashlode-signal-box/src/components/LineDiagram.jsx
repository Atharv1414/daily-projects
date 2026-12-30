import { BRANCH, CROSSING, DOWN, placeOn, ROUTES, SET_ROADS, SIGNALS, TRACKS, UP } from '../box/line.js'
import { lever } from '../box/levers.js'
import { isPulled } from '../box/locking.js'
import { armIsOff } from '../box/trains.js'

const POST = 40
/* Where each arm hangs. Signals for trains to Ashlode stand above their line and point right; the others hang below and point left. */
const ARMS = [
  { n: 1, x: SIGNALS[1].x, foot: DOWN - 12, east: true },
  { n: 3, x: SIGNALS[3].x - 52, foot: DOWN - 12, east: true, short: true },
  { n: 2, x: SIGNALS[2].x + 14, foot: DOWN - 12, east: true },
  { n: 4, x: SIGNALS[4].x, foot: DOWN - 12, east: true },
  { n: 9, x: SIGNALS[9].x, foot: BRANCH + 54 },
  { n: 11, x: SIGNALS[11].x, foot: UP + 56 },
  { n: 12, x: SIGNALS[12].x, foot: UP + 56 },
  { n: 13, x: SIGNALS[13].x, foot: UP + 56 },
]

function Signal({ box, n, x, foot, east = false, short = false }) {
  const height = short ? POST - 14 : POST
  const distant = lever(n).kind === 'distant'
  const off = armIsOff(box, n)
  const side = east ? 1 : -1
  return (
    <g className="signal" transform={`translate(${x} ${foot})`}>
      <path className="signal__post" d={`M0 0V${-height}M-6 0H6`} />
      <g className={`signal__arm${distant ? ' signal__arm--distant' : ''}`} style={{ transform: `translateY(${-height + 4}px) rotate(${off ? -45 * side : 0}deg)` }}>
        <path d={distant ? `M0 -5H${32 * side}L${26 * side} 0L${32 * side} 5H0Z` : `M0 -5H${32 * side}V5H0Z`} />
        <path className="signal__stripe" d={distant ? `M${17 * side} -5L${12 * side} 0L${17 * side} 5H${21 * side}L${16 * side} 0L${21 * side} -5Z` : `M${19 * side} -5H${24 * side}V5H${19 * side}Z`} />
      </g>
      <text x={-12 * side} y={-height / 2 + 6} textAnchor={east ? 'end' : 'start'}>{n}</text>
    </g>
  )
}

const CARS = [15, 50, 85]

function Train({ train, stepped }) {
  const at = stepped && !train.stoppedAt ? Math.floor(train.at / 90) * 90 : train.at
  const stone = train.route.endsWith('Branch')
  const goingLeft = train.route.startsWith('up')
  return (
    <g className={`train${stone ? ' train--stone' : ''}`}>
      {CARS.map((back, i) => {
        const { x, y, angle } = placeOn(ROUTES[train.route], Math.max(0, at - back))
        const upright = goingLeft ? angle + 180 : angle
        return (
          <g key={back} transform={`translate(${x} ${y}) rotate(${upright}) scale(${goingLeft ? -1 : 1} 1)`} className={i === 0 ? 'train__engine' : 'train__car'}>
            <rect x="-16" y="-9" width="32" height="15" rx={i === 0 ? 5 : 2} />
            {i === 0 && <path className="train__cab" d="M-16 -15H-5V-8H-16ZM8 -14H12V-8H8Z" />}
            {i > 0 && !stone && <path className="train__glass" d="M-12 -5H-5V0H-12ZM-2 -5H5V0H-2ZM8 -5H13V0H8Z" />}
            {i > 0 && stone && <path className="train__load" d="M-14 -9L-6 -14L2 -12L8 -14L14 -9Z" />}
          </g>
        )
      })}
    </g>
  )
}

/** In words, for people who cannot see the picture. */
export function describe(box) {
  const clear = [2, 3, 4, 9, 11, 12].filter((n) => armIsOff(box, n))
  const road = isPulled(box.frame, 14) ? 'The crossing gates are shut across the road.' : 'The road is open.'
  const signals = clear.length ? `Clear: ${clear.map((n) => `${n}, ${lever(n).name}`).join('; ')}.` : 'Every stop signal is at danger.'
  return `Diagram of the junction. ${signals} ${road} Points are set for the ${isPulled(box.frame, 6) ? 'branch' : 'main line'}.`
}

export default function LineDiagram({ box, stepped = false }) {
  const shut = isPulled(box.frame, 14)
  return (
    <svg className="line" viewBox="0 0 1000 264" role="img" aria-label={describe(box)}>
      <path className="line__road" d={`M${CROSSING} 88V244`} />
      <path className="line__road-mark" d={`M${CROSSING} 88V244`} />
      {TRACKS.map((t) => <path key={t.id} className="line__track" d={t.d} />)}
      {[6, 7].map((n) => <path key={n} className="line__set" d={SET_ROADS[n][isPulled(box.frame, n) ? 'pulled' : 'back']} />)}
      <g className="line__points">
        <text x="600" y={DOWN + 26} textAnchor="middle">6</text>
        <text x="480" y={(DOWN + UP) / 2 - 12} textAnchor="end">7</text>
      </g>

      <g className="line__house" transform="translate(276 28)">
        <path className="line__roof" d="M-4 18L8 0H62L74 18Z" />
        <rect x="0" y="18" width="70" height="26" className="line__glass" />
        <path className="line__bars" d="M14 18V44M28 18V44M42 18V44M56 18V44M0 31H70" />
        <rect x="0" y="44" width="70" height="28" className="line__brick" />
      </g>

      {box.trains.map((t) => <Train key={t.id} train={t} stepped={stepped} />)}

      <g className={`gates${shut ? ' gates--shut' : ''}`}>
        <g style={{ transform: `translate(${CROSSING - 20}px, 104px) rotate(${shut ? 0 : 90}deg)` }}><path d="M0 0H40" /><circle cx="20" r="6" /></g>
        <g style={{ transform: `translate(${CROSSING + 20}px, 224px) rotate(${shut ? 180 : 270}deg)` }}><path d="M0 0H40" /><circle cx="20" r="6" /></g>
      </g>
      {ARMS.map((arm) => <Signal key={arm.n} box={box} {...arm} />)}

      <g className="line__places">
        <text x="6" y="166">Merrow</text>
        <text x="994" y="166" textAnchor="end">Ashlode</text>
        <text x="994" y="42" textAnchor="end">Tern Quarry</text>
      </g>
    </svg>
  )
}
