import { useMemo } from 'react'
import Sheet from '../components/Sheet.jsx'
import { hogToHog, speedFor, thrown, trace } from '../ice/stones.js'
import { iceAfter } from '../ice/surface.js'
import { Link, useRouter } from '../lib/router.jsx'

const DAY = [
  ['05:30', 'Scrape', 'A machine with a five-foot blade shaves off yesterday. What is left is flat to within half a millimetre.'],
  ['06:15', 'Pebble', 'Somebody walks backwards down the sheet, swinging a can of warm water. Thousands of droplets freeze where they land.'],
  ['06:40', 'Nip', 'A second blade takes the tops off the droplets, so the stone has something level to ride on.'],
  ['07:00', 'Run the stones', 'All sixteen go up and down twice. A cold stone runs true. A warm one melts the ice and stops.'],
  ['09:30', 'First game', 'The ice is a little slow. It gets quicker as people play on it.'],
]
const BROOM = 0.6
const SPEED = speedFor(0)

export default function Ice() {
  const { params, go } = useRouter()
  const asked = Number(params.get('hours') ?? 0)
  const hours = asked >= 0 && asked <= 8 ? asked : 0
  const ice = useMemo(() => iceAfter(hours), [hours])
  const { points, world } = useMemo(() => trace([], { broom: BROOM * -1, speed: SPEED, turn: 'in' }, ice), [ice])
  const stone = thrown(world)
  const seconds = hogToHog(SPEED, ice.friction)
  const past = stone.x
  const where = stone.out ? 'It slides right through the rings and out of play.'
    : Math.abs(past) < 0.3 ? 'It stops level with the middle.'
      : `It stops ${Math.abs(past).toFixed(1)} m ${past > 0 ? 'too long' : 'too short'}.`
  return (
    <div className="ice">
      <section className="ice__top">
        <div>
          <h1>Same throw, different ice</h1>
          <p className="lead">Curling ice is not smooth. It is covered in frozen drops, and they wear down as people play. Move the clock and watch one perfect throw go wrong.</p>
          <label className="dial dial--wide">
            <span className="dial__name">Hours since the ice was pebbled</span>
            <input type="range" min="0" max="8" step="0.5" value={hours} aria-valuetext={`${hours} hours`} onChange={(e) => go(`/ice?hours=${e.target.value}`, { replace: true })} />
            <span className="dial__value">{hours === 1 ? '1 hour' : `${hours} hours`}</span>
          </label>
        </div>
        <div className="ice__sheet">
          <Sheet stones={stone.out ? [] : [stone]} path={points} label={`The rings. ${where}`} />
          <p role="status"><strong>{where}</strong> {seconds === null ? 'It never reaches the second hog line.' : `Hog line to hog line: ${seconds.toFixed(1)} seconds.`} It bends {Math.abs(points.at(-1)[1] + BROOM * (1 + points.at(-1)[0] / 28.35)).toFixed(1)} m.</p>
        </div>
      </section>
      <section className="day">
        <h2>Four hours before you arrive</h2>
        <ol>
          {DAY.map(([time, name, text]) => <li key={time}><time>{time}</time><h3>{name}</h3><p>{text}</p></li>)}
        </ol>
      </section>
      <p className="ice__end">Want to feel it for yourself? <Link to="/try">Come and try it</Link>.</p>
    </div>
  )
}
