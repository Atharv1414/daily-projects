import { useState } from 'react'
import CountUp from '../components/bits/CountUp.jsx'
import Sentence from '../components/Sentence.jsx'
import { chartForAge, hear, SENTENCES, writeChart } from '../lib/hearing.js'
import { Link } from '../router.jsx'

const ACROSS_A_ROOM = { distance: 3, room: 'quiet' }
const lostAt = (age) => {
  const { total, heard } = hear(SENTENCES.fish, chartForAge(age), ACROSS_A_ROOM)
  return total - heard
}

export default function Home() {
  const [age, setAge] = useState(70)
  const [distance, setDistance] = useState(1)
  const chart = chartForAge(age)
  const rounded = chart.map((v) => Math.round(v / 5) * 5)

  return (
    <>
      <section className="hero" aria-labelledby="hero-title">
        <Sentence words={SENTENCES.fish} charts={chart} place={{ distance, room: 'quiet' }} className="sentence--hero" />
        <div className="hero__controls">
          <label className="range">
            <span>Typical hearing at age <b>{age}</b></span>
            <input type="range" min="20" max="90" value={age} onChange={(e) => setAge(Number(e.target.value))} />
          </label>
          <label className="range">
            <span>Said from <b>{distance} {distance === 1 ? 'metre' : 'metres'}</b> away</span>
            <input type="range" min="1" max="6" value={distance} onChange={(e) => setDistance(Number(e.target.value))} />
          </label>
        </div>
        <div className="hero__words">
          <h1 id="hero-title">Hearing loss doesn’t turn the volume down. It takes letters out.</h1>
          <div>
            <p>
              High, quiet sounds like <b>s</b>, <b>f</b> and <b>th</b> go first. That is why people seem to mumble while the
              television sounds loud enough. A check takes 45 minutes, costs £45 and ends with a chart you can take home.
            </p>
            <p className="actions">
              <Link to="/book?service=check" className="button">Book a hearing check</Link>
              <Link to={`/listen#${writeChart({ right: rounded, left: rounded })}`}>See this on a chart</Link>
            </p>
          </div>
        </div>
      </section>

      <section className="ladder" aria-labelledby="ladder-title">
        <h2 id="ladder-title">Sounds missing from that one sentence, said from three metres away</h2>
        <ol>
          {[30, 40, 50, 60, 80].map((years) => (
            <li key={years} style={{ '--share': lostAt(years) / 22 }}>
              <span className="ladder__age">at {years}</span>
              <strong><CountUp to={lostAt(years)} /></strong>
            </li>
          ))}
        </ol>
        <p>Typical figures for people with healthy ears. Yours may be better or worse at any age, which is what the check is for.</p>
      </section>

      <section className="first-visit" aria-labelledby="first-title">
        <h2 id="first-title">What happens at a check</h2>
        <dl>
          <div><dt>First 10 minutes</dt><dd>We talk. Where do you struggle: the pub, the phone, one person’s voice? Then we look in your ears.</dd></div>
          <div><dt>Next 20</dt><dd>You sit in the booth and press a button when you hear a tone, however faint. Each ear has its turn.</dd></div>
          <div><dt>Last 15</dt><dd>We read the chart together, with real words on it. If you don’t need anything, we say so and you go home.</dd></div>
        </dl>
      </section>
    </>
  )
}
