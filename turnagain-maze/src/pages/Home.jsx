import { useState } from 'react'
import CountUp from '../components/bits/CountUp.jsx'
import DayStrip from '../components/DayStrip.jsx'
import Level from '../components/Level.jsx'
import MazePlan from '../components/MazePlan.jsx'
import { Link, useRouter } from '../lib/router.jsx'
import { useNow } from '../lib/useNow.js'
import { mazeOn } from '../maze/day.js'
import { GATE_COUNT } from '../maze/planting.js'
import { closedReason, hoursOn, longDate, openDays } from '../visit/calendar.js'

export default function Home() {
  const { params, go } = useRouter()
  const now = useNow()
  const [shown, setShown] = useState(false)
  const days = openDays(now, 7)
  const date = days.includes(params.get('date')) ? params.get('date') : days[0]
  const maze = mazeOn(date)
  const isToday = date === now.date
  const closedToday = !hoursOn(now.date)

  const select = (next) => {
    setShown(false)
    go(next === days[0] ? '/' : `/?date=${next}`, { replace: true })
  }

  return (
    <>
      <section className="hero">
        <div className="hero__words">
          <h1>The hedges stay put. The gates&nbsp;don’t.</h1>
          <p className="lead">
            Turnagain is a round yew maze with {GATE_COUNT} gates. Every morning before opening, the keeper walks the paths and
            shuts some of them, so the way you found last time is gone.
          </p>
          <p className="actions">
            <Link to={`/book?date=${date}`} className="button">Book {isToday ? 'today' : longDate(date)}</Link>
            <Link to={`/walk?date=${date}`} className="button button--plain">Walk it on this page first</Link>
          </p>
          {closedToday && (
            <p className="notice">
              {closedReason(now.date)}. We open again on {longDate(days[0])}.
            </p>
          )}
        </div>
        <figure className="hero__maze">
          <MazePlan
            key={date}
            maze={maze}
            label={`Plan of the maze on ${longDate(date)}, with ${maze.shut.size} gates shut. The way in is at the bottom and the mound is in the middle.`}
            routes={shown ? [{ name: 'short', cells: maze.route, drawn: true }] : []}
          />
          <figcaption>
            <span className="key"><i className="key__shut" /> Gate shut</span>
            <span className="key"><i className="key__open" /> Gate open</span>
            <button type="button" className="link" aria-pressed={shown} onClick={() => setShown(!shown)}>
              {shown ? 'Hide the way in' : 'Show me the way in'}
            </button>
          </figcaption>
        </figure>
      </section>

      <DayStrip days={days} today={now.date} selected={date} onSelect={select} />

      <section className="report" aria-labelledby="report">
        <div>
          <h2 id="report">{isToday ? 'Today’s maze' : longDate(date)}</h2>
          <p className="report__level"><Level level={maze.level} /></p>
          <p>{maze.level.line}</p>
        </div>
        <dl>
          <div>
            <dt>Gates shut</dt>
            <dd><CountUp key={date} to={maze.shut.size} /> <span>of {GATE_COUNT}</span></dd>
          </div>
          <div>
            <dt>Shortest way to the mound</dt>
            <dd><CountUp key={date} to={maze.steps} /> <span>steps, {maze.choices} choices</span></dd>
          </div>
          <div>
            <dt>If you turn at random</dt>
            <dd><CountUp key={date} to={maze.randomSteps} /> <span>steps on average</span></dd>
          </div>
          <div>
            <dt>Right hand on the hedge</dt>
            <dd className="report__word">
              {maze.rightHand ? 'Gets you there' : 'Fails'}
              <span>{maze.rightHand ? `in ${maze.rightHand.length - 1} steps` : 'you end up back at the way in'}</span>
            </dd>
          </div>
        </dl>
      </section>

      <section className="trick">
        <h2>The old trick is not to be trusted</h2>
        <div className="columns">
          <p>
            Keep one hand on the hedge and you will always get to the middle. Everybody’s uncle knows this one. It works only
            when the hedge you are touching joins up with the hedge around the mound.
          </p>
          <p>
            Here, shutting one gate can cut the mound off on an island of its own. On those days the trick walks you politely
            around the outside and hands you back to the car park. It fails on about two days in three.
          </p>
        </div>
        <Link to="/hedge" className="button button--plain">See what the gates do</Link>
      </section>
    </>
  )
}
