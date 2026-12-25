import { useMemo, useState } from 'react'
import MazePlan from '../components/MazePlan.jsx'
import { levelOf, shutGates } from '../maze/day.js'
import { GATES, GATE_COUNT } from '../maze/planting.js'
import { randomFrom, shuffled } from '../maze/random.js'
import { rightHandRoute, shortestRoute } from '../maze/solve.js'

const MOST = 20
const YEAR = [
  ['February', 'Feed the roots and mend the paths while the ground is soft.'],
  ['April', 'New growth starts. We open every day.'],
  ['June', 'Leave it alone. There are wrens in there.'],
  ['August', 'The long clip begins. Two people, 1.4 miles of hedge, both sides and the top.'],
  ['October', 'Clippings are swept up and the last soft edges squared off.'],
  ['December', 'Frost shows up every line. The best month to see the plan from the mound.'],
]

/** Every number of shut gates from none to MOST, always adding to the same order, so the line is one story. */
function useMorning(order) {
  return useMemo(() => {
    const gates = shuffled(GATES, randomFrom(`morning ${order}`))
    return Array.from({ length: MOST + 1 }, (_, wanted) => {
      const { open, shut, ways } = shutGates(gates, wanted)
      const route = shortestRoute(ways)
      return { open, shut: new Set(shut), ways, route, steps: route.length - 1, rightHand: rightHandRoute(ways) }
    })
  }, [order])
}

export default function Hedge() {
  const [order, setOrder] = useState(1)
  const [count, setCount] = useState(8)
  const morning = useMorning(order)
  const maze = morning[count]

  return (
    <>
      <section className="page-head">
        <h1>One hedge, planted in 1987. A new maze every morning.</h1>
        <p className="lead">
          Margaret and Tom Pellow planted 2,100 yews in a field that was too wet for anything else. By the time the hedge was
          tall enough to get lost in, they knew it by heart. So they put in gates.
        </p>
      </section>

      <section className="gates" aria-labelledby="gates">
        <div className="gates__plan">
          <MazePlan maze={maze} label={`The maze with ${count} of ${GATE_COUNT} gates shut. The shortest way in is ${maze.steps} steps.`} routes={[{ name: 'short', cells: maze.route }]} />
        </div>
        <div className="gates__words">
          <h2 id="gates">Shut some gates yourself</h2>
          <p>
            Most gates change nothing. Then one closes across the short way in, and everybody has to go round. The keeper’s rule
            is that no path may ever be sealed off, so there is always a way home.
          </p>
          <label htmlFor="shut">Gates shut: <strong>{count}</strong> of {GATE_COUNT}</label>
          <input id="shut" type="range" min="0" max={MOST} value={count} onChange={(e) => setCount(Number(e.target.value))} aria-valuetext={`${count} gates shut, ${maze.steps} steps, ${levelOf(maze.steps).name}`} />
          <Steps morning={morning} count={count} />
          <p role="status">
            Shortest way in: <strong>{maze.steps} steps</strong>, {levelOf(maze.steps).name.toLowerCase()}. Right hand on the hedge:{' '}
            <strong>{maze.rightHand ? `${maze.rightHand.length - 1} steps` : 'never arrives'}</strong>.
          </p>
          <button type="button" className="button button--plain" onClick={() => setOrder(order + 1)}>Try the gates in another order</button>
        </div>
      </section>

      <section className="year" aria-labelledby="year">
        <h2 id="year">The hedge’s year</h2>
        <dl>
          {YEAR.map(([month, line]) => (
            <div key={month}><dt>{month}</dt><dd>{line}</dd></div>
          ))}
        </dl>
      </section>
    </>
  )
}

/** Shortest route for each number of shut gates, as steps, with the chosen one marked. */
function Steps({ morning, count }) {
  const width = 300
  const height = 96
  const most = Math.max(...morning.map((m) => m.steps))
  const x = (i) => (i / (MOST + 1)) * width
  const y = (steps) => height - (steps / most) * (height - 18)
  const line = morning.map((m, i) => `${i === 0 ? 'M' : 'L'}${x(i)} ${y(m.steps)}H${x(i + 1)}`).join('')
  return (
    <svg className="steps" viewBox={`0 0 ${width} ${height + 2}`} role="img" aria-label={`Shortest way in for each number of shut gates: ${morning[0].steps} steps with none shut, ${morning[MOST].steps} with ${MOST} shut.`}>
      <rect className="steps__now" x={x(count)} width={x(1)} y={y(morning[count].steps)} height={height - y(morning[count].steps)} />
      <path className="steps__line" d={line} />
      <text x={Math.min(x(count) + x(1) / 2, width - 14)} y={y(morning[count].steps) - 6} textAnchor="middle">{morning[count].steps}</text>
    </svg>
  )
}
