import { BROOMS, SPEEDS } from '../ice/skip.js'

const W = 12
const H = 8
const tone = (value, want) => (value >= want ? 'made' : value > 0 ? 'some' : value === 0 ? 'blank' : value === -1 ? 'down' : 'bad')

/** Every shot on a grid of aim and weight, coloured by how it ends. Pointing at one chooses it. */
export default function ShotMap({ map, shot, want, onPick }) {
  const made = map.flat().filter((v) => v >= want).length
  const pick = (event) => {
    const box = event.currentTarget.getBoundingClientRect()
    const s = Math.floor(((event.clientX - box.left) / box.width) * SPEEDS.length)
    const b = Math.floor(((event.clientY - box.top) / box.height) * BROOMS.length)
    if (SPEEDS[s] && BROOMS[b] !== undefined) onPick({ speed: SPEEDS[s], broom: BROOMS[b] })
  }
  return (
    <figure className="map">
      <figcaption>
        Each square is one throw with this turn and this sweeping. <strong>{made} of {map.flat().length}</strong> make the shot.
      </figcaption>
      <div className="map__frame">
        <span className="map__axis map__axis--y" aria-hidden="true">Broom</span>
        <svg viewBox={`0 0 ${SPEEDS.length * W} ${BROOMS.length * H}`} role="img" aria-label={`Map of shots: weight runs left to right and broom runs top to bottom. ${made} of ${map.flat().length} make the shot.`} onClick={pick}>
          {map.map((row, b) => row.map((value, s) => (
            <rect key={`${BROOMS[b]} ${SPEEDS[s]}`} className={`map__cell map__cell--${tone(value, want)}`} x={s * W} y={b * H} width={W - 1} height={H - 1} />
          )))}
          <circle className="map__now" cx={((shot.speed - SPEEDS[0]) / 0.05 + 0.5) * W} cy={((shot.broom - BROOMS[0]) / 0.2 + 0.5) * H} r="6" />
        </svg>
        <span className="map__axis map__axis--x" aria-hidden="true">Weight: guard to hard take-out</span>
      </div>
      <ul className="map__key">
        <li><i className="map__swatch map__cell--made" />Makes the shot</li>
        <li><i className="map__swatch map__cell--some" />You score, but not enough</li>
        <li><i className="map__swatch map__cell--blank" />Nobody scores</li>
        <li><i className="map__swatch map__cell--down" />Yellow scores one</li>
        <li><i className="map__swatch map__cell--bad" />Yellow scores more</li>
      </ul>
    </figure>
  )
}
