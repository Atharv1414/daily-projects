import { useState } from 'react'
import AnimatedContent from '../components/bits/AnimatedContent.jsx'
import Caller, { PlayButton } from '../components/Caller.jsx'
import DanceFloor, { Emblem, useDancers } from '../components/DanceFloor.jsx'
import { longDate, publicDances, today } from '../booking/booking.js'
import { DANCES, findDance } from '../dance/dances.js'
import { useClock } from '../lib/clock.js'
import { Link } from '../lib/router.jsx'

const SHOWN = ['plait', 'rivers', 'magpie', 'lantern']

function LiveFloor({ dance, onNext }) {
  const dancers = useDancers(dance)
  const { performance, draw } = dancers
  const { bar, playing, setPlaying } = useClock(performance.bars, draw, { autoplay: true })
  return (
    <>
      <div className="hero__floor">
        <DanceFloor
          dance={dance}
          dancers={dancers}
          trails="all"
          label={`${performance.ids.length} people dancing ${dance.name}, seen from above, with the lines their feet follow`}
        />
      </div>
      <Caller performance={performance} bar={bar}>
        <div className="caller__controls">
          <PlayButton playing={playing} onClick={() => setPlaying(!playing)} />
          <button type="button" className="button button--quiet" onClick={onNext}>
            Another dance
          </button>
          <Link to={`/dances/${dance.id}`} className="caller__name">
            {dance.name}
          </Link>
        </div>
      </Caller>
    </>
  )
}

export default function Home() {
  const [shown, setShown] = useState(0)
  const dance = findDance(SHOWN[shown % SHOWN.length])
  return (
    <>
      <section className="hero boards">
        <div className="hero__lines" aria-hidden="true" />
        <div className="hero__words">
          <h1>
            Nobody knows the steps. <em>That’s the caller’s job.</em>
          </h1>
          <p>
            Loose Boards is four musicians and a caller who has taught weddings, rugby clubs and one very reluctant
            planning committee. Come as you are. We tell you where to stand.
          </p>
          <p className="hero__go">
            <Link to="/evening" className="button">
              Plan your evening
            </Link>
          </p>
        </div>
        <LiveFloor key={dance.id} dance={dance} onNext={() => setShown(shown + 1)} />
      </section>

      <section className="drawings">
        <div className="drawings__intro">
          <h2>Every dance leaves a drawing</h2>
          <p>
            If your shoes were chalked, this is what we would sweep up. Each picture is the path of every dancer, once
            through the tune. <span className="key key--lark">Larks</span> start on the left of a couple and{' '}
            <span className="key key--robin">robins</span> on the right. Be whichever you like.
          </p>
        </div>
        <ul className="drawings__list">
          {DANCES.map((d) => (
            <li key={d.id}>
              <Link to={`/dances/${d.id}`} className="drawing">
                <Emblem dance={d} />
                <span className="drawing__name">{d.name}</span>
                <span className="drawing__shape">{d.shape}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section className="split">
        <AnimatedContent className="split__main">
          <h2>How a night goes</h2>
          <ol className="night">
            <li>
              <b>Walk it.</b> The caller talks everybody through the dance with no music. It takes three minutes and there
              is a lot of laughing.
            </li>
            <li>
              <b>Dance it.</b> The band starts and the caller keeps calling. By the third time through, people stop
              listening because they don’t need to.
            </li>
            <li>
              <b>Sit down.</b> Three minutes to find your drink and somebody new to dance with. Then the next one.
            </li>
          </ol>
          <p>
            Five or six dances and a break fill two hours. Give us the size of your hall and we can{' '}
            <Link to="/evening">suggest an order that works</Link>.
          </p>
        </AnimatedContent>
        <AnimatedContent className="split__side" delay={0.08}>
          <h2>Try one first</h2>
          <p>We play a public dance on the second Saturday of the month. £9 on the door, children free, no partner needed.</p>
          <ul className="dates">
            {publicDances(today()).map(({ date, hall }) => (
              <li key={date}>
                <time dateTime={date}>{longDate(date)}</time>
                <span>{hall}, 7.30pm</span>
              </li>
            ))}
          </ul>
        </AnimatedContent>
      </section>
    </>
  )
}
