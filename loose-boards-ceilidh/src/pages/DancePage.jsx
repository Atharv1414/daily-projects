import { useState } from 'react'
import Caller, { PlayButton } from '../components/Caller.jsx'
import DanceFloor, { useDancers } from '../components/DanceFloor.jsx'
import Meter from '../components/Meter.jsx'
import { DANCES } from '../dance/dances.js'
import { figureAt, footprint } from '../dance/perform.js'
import { useClock } from '../lib/clock.js'
import { Link, setSearchParam, useSearchParam } from '../lib/router.jsx'

const who = (id) => `${id[0] === 'L' ? 'Lark' : 'Robin'} ${Number(id.slice(1)) + 1}`

export default function DancePage({ dance }) {
  const dancers = useDancers(dance)
  const { performance, draw } = dancers
  const { bar, playing, setPlaying, speed, setSpeed, seek } = useClock(performance.bars, draw)
  const [trails, setTrails] = useState(false)
  const asked = useSearchParam('as')
  const follow = performance.ids.includes(asked) ? asked : null
  const now = figureAt(performance, bar)
  const { width, height } = footprint(dance)
  const next = DANCES[(DANCES.indexOf(dance) + 1) % DANCES.length]

  return (
    <div className="study">
      <div className="study__floor boards">
        <DanceFloor
          dance={dance}
          dancers={dancers}
          trails={trails ? 'all' : 'none'}
          follow={follow}
          label={`${dance.name} from above. Bar ${bar + 1}: ${now.name}.`}
        />
      </div>

      <div className="study__side">
        <p className="study__back">
          <Link to="/dances">All dances</Link>
        </p>
        <h1>{dance.name}</h1>
        <p>{dance.blurb}</p>

        <div className="deck">
          <Caller performance={performance} bar={bar} />
          <label className="deck__seek">
            <span>
              Bar {bar + 1} of {performance.bars}
            </span>
            <input
              type="range"
              min="0"
              max={performance.bars - 1}
              value={bar}
              aria-valuetext={`Bar ${bar + 1}, ${now.name}`}
              onChange={(e) => seek(Number(e.target.value))}
            />
          </label>
          <div className="deck__row">
            <PlayButton playing={playing} onClick={() => setPlaying(!playing)} />
            <label className="field-inline">
              Speed
              <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
                <option value="0.5">Walk it</option>
                <option value="1">With the band</option>
                <option value="2">Whizz through</option>
              </select>
            </label>
            <label className="field-inline">
              Be
              <select value={follow ?? ''} onChange={(e) => setSearchParam('as', e.target.value)}>
                <option value="">nobody, just watch</option>
                {performance.ids.map((id) => (
                  <option key={id} value={id}>
                    {who(id)}
                  </option>
                ))}
              </select>
            </label>
            <label className="tick">
              <input type="checkbox" checked={trails} onChange={(e) => setTrails(e.target.checked)} />
              Chalk every shoe
            </label>
          </div>
        </div>

        <h2>What the caller says</h2>
        <ol className="figures">
          {performance.timeline.map((figure) => (
            <li key={figure.from}>
              <button type="button" aria-current={figure === now ? 'step' : undefined} onClick={() => seek(figure.from)}>
                <span className="figures__bars">
                  {figure.bars} <span>bars</span>
                </span>
                <span className="figures__name">{figure.name}</span>
                <span className="figures__say">{figure.say}</span>
              </button>
            </li>
          ))}
        </ol>

        <dl className="facts">
          <Meter label="Puff" value={dance.energy} low="a stroll" high="a sprint" />
          <Meter label="Easy to pick up" value={dance.ease} low="tricky" high="very easy" />
          <div>
            <dt>People to a set</dt>
            <dd>{dance.open ? 'any number' : performance.ids.length}</dd>
          </div>
          <div>
            <dt>{dance.open ? 'Clear floor for seven couples' : 'Clear floor for one set'}</dt>
            <dd>
              {width.toFixed(1)} × {height.toFixed(1)} m
            </dd>
          </div>
        </dl>
        <p className="study__next">
          Next: <Link to={`/dances/${next.id}`}>{next.name}</Link>
        </p>
      </div>
    </div>
  )
}
