import { useEffect, useRef, useState } from 'react'
import { due, report, TIMETABLE, wallClock } from '../box/shift.js'
import { newBox, offer, SERVICES } from '../box/trains.js'
import Bench from '../components/Bench.jsx'
import { useBox } from '../lib/useBox.js'
import { Link } from '../lib/router.jsx'

const KEY = 'ashlode-best-shift'
const readBest = () => {
  try {
    const value = Number(window.localStorage.getItem(KEY) ?? NaN)
    return Number.isFinite(value) ? value : null
  } catch {
    return null
  }
}

const send = (box) => due(box.clock, box.nextId - 1).reduce((b, t) => offer(b, t.route, t.label), box)

export default function Shift() {
  const [stage, setStage] = useState('ready') // ready, on, paused
  const { box, answer, pull, reset } = useBox({ running: stage === 'on', alwaysRunning: true, beforeTick: send })
  const [best, setBest] = useState(readBest)
  const finished = box.gone.length === TIMETABLE.length
  const summary = finished ? report(box) : null
  const heading = useRef(null)

  const waited = summary?.waited
  useEffect(() => {
    if (waited === undefined) return
    heading.current?.focus()
    setBest((old) => {
      const next = old === null ? waited : Math.min(old, waited)
      try {
        window.localStorage.setItem(KEY, String(next))
      } catch {
        // Not kept: the score still shows until the page is closed.
      }
      return next
    })
  }, [waited])

  useEffect(() => {
    if (finished) setStage('ready')
  }, [finished])

  const begin = () => {
    reset(newBox())
    setStage('on')
  }

  const status = (label) => {
    if (box.gone.some((t) => t.label === label)) return 'gone'
    const train = box.trains.find((t) => t.label === label)
    if (train) return train.stoppedAt ? `waiting at ${train.stoppedAt}` : 'on the line'
    return box.queue.some((t) => t.label === label) ? 'held at the next box' : 'to come'
  }

  return (
    <section className="page page--wide">
      <h1>A Saturday morning</h1>
      <p className="lead">Six trains between 10.14 and 10.45. A train is only late if it has to stop at a signal, so set the road before it arrives. The clock runs six times faster than yours.</p>

      <div className="shift__bar">
        <p className="shift__clock"><span className="visually-hidden">The time in the box is </span>{wallClock(box.clock)}</p>
        <p>Trains kept waiting: <b>{Math.round(box.waited)} seconds</b></p>
        {stage === 'ready' && <button type="button" className="button button--solid" onClick={begin}>{finished ? 'Work it again' : 'Take over the box'}</button>}
        {stage === 'on' && <button type="button" className="button" onClick={() => setStage('paused')}>Pause</button>}
        {stage === 'paused' && <button type="button" className="button button--solid" onClick={() => setStage('on')}>Carry on</button>}
      </div>

      {summary && (
        <div className="shift__report">
          <h2 ref={heading} tabIndex={-1}>The train register is signed</h2>
          <p>{summary.verdict}</p>
          <ul>
            <li><b>{summary.waited}</b> seconds of trains standing at signals</li>
            <li><b>{summary.road}</b> seconds with the road shut</li>
            <li><b>{summary.moves}</b> lever movements</li>
          </ul>
          {best !== null && <p>Your best morning so far: {best} seconds.</p>}
        </div>
      )}

      <Bench box={box} answer={answer} onPull={pull} />

      <h2>Booked this morning</h2>
      <ol className="register">
        {TIMETABLE.map((t) => (
          <li key={t.label} data-state={status(t.label)}>
            <b>{t.label}</b>
            <span>{SERVICES[t.route].from} to {SERVICES[t.route].to}</span>
            <span className="register__levers">Signals {SERVICES[t.route].wants.join(' and ')}</span>
            <span className="register__state">{status(t.label)}</span>
          </li>
        ))}
      </ol>
      <p>Stuck? <Link to="/locking">The locking table</Link> shows what each signal needs. A signal goes back to danger behind each train, and its lever must be put back before you can use it again.</p>
    </section>
  )
}
