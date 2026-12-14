import CountUp from '../components/bits/CountUp.jsx'
import FadeContent from '../components/bits/FadeContent.jsx'
import MoonGlyph from '../components/MoonGlyph.jsx'
import SkyChart from '../components/SkyChart.jsx'
import { useNow } from '../lib/now.js'
import { publicSessions } from '../lib/sessions.js'
import { highlights, nightSummary, skyAt } from '../lib/sky.js'
import { eveningInstant, formatDate, formatTime, isoDate } from '../lib/time.js'

export default function Home() {
  const now = useNow()
  const today = isoDate(now)
  const sky = skyAt(eveningInstant(today, 9 * 60))
  const night = nightSummary(today)
  const starsUp = sky.stars.filter((s) => s.alt > 0).length
  const best = highlights(sky).filter((h) => h.kind !== 'star').slice(0, 3)
  const next = publicSessions(today, 3).slice(0, 3)
  const moonPct = Math.round(sky.moon.illumination * 100)

  return (
    <>
      <section className="hero page">
        <div className="hero__text">
          <p className="eyebrow">53.79° N · 2.04° W · a Bortle 3 sky</p>
          <h1>Come and see the sky over Ferncliffe Moor</h1>
          <p className="lede">
            Thirty volunteers, a 16-inch telescope under a hand-turned dome, and one of the darkest skies within
            an hour of Leeds and Manchester. Public evenings every Friday and Saturday from autumn to spring, school
            visits on weekdays.
          </p>
          <div className="hero__actions">
            <a className="button button--primary" href="#/visit">Book a public evening</a>
            <a className="button" href={`#/sky?date=${today}&t=540`}>Explore tonight’s sky</a>
          </div>
        </div>
        <figure className="hero__sky">
          <SkyChart sky={sky} id="hero-sky" ring size={460} />
          <figcaption>
            Tonight at 21:00 from the moor. North is at the top and east on the left, as if you lay on your back
            with your head to the north.
          </figcaption>
        </figure>
      </section>

      <section className="tonight" aria-labelledby="tonight-title">
        <div className="page">
          <h2 id="tonight-title">Tonight from the moor <span className="tonight__date">{formatDate(now)}</span></h2>
          <dl className="tonight__figures">
            <div>
              <dt>Sunset</dt>
              <dd className="figure">{night.evening.sunset ? formatTime(night.evening.sunset) : '—'}</dd>
            </div>
            <div>
              <dt>Hours of true darkness</dt>
              <dd className="figure"><CountUp to={night.darkHours} decimals={1} /></dd>
            </div>
            <div>
              <dt>Moon lit</dt>
              <dd className="figure figure--moon">
                <MoonGlyph illumination={sky.moon.illumination} waxing={sky.moon.waxing} size={36} label={sky.moon.name} />
                <CountUp to={moonPct} suffix="%" />
              </dd>
            </div>
            <div>
              <dt>Bright stars above the horizon at 21:00</dt>
              <dd className="figure"><CountUp to={starsUp} /></dd>
            </div>
          </dl>
          {best.length > 0 && (
            <p className="tonight__best">
              Worth looking for: {best.map((b, i) => (
                <span key={b.label}>{i > 0 && (i === best.length - 1 ? ' and ' : ', ')}<strong>{b.label}</strong> ({b.detail})</span>
              ))}.
            </p>
          )}
        </div>
      </section>

      <FadeContent as="section" className="page timetable" aria-labelledby="next-title">
        <div className="timetable__head">
          <h2 id="next-title">Next public evenings</h2>
          <a href="#/visit">All dates and prices</a>
        </div>
        <ol className="timetable__list">
          {next.map((s) => (
            <li key={s.id} className={`timetable__row timetable__row--${s.theme}`}>
              <span className="timetable__date">
                <span className="timetable__day">{formatDate(s.start, { weekday: 'short' })}</span>
                <span className="timetable__num">{formatDate(s.start, { day: 'numeric' })}</span>
                <span className="timetable__month">{formatDate(s.start, { month: 'short' })}</span>
              </span>
              <span className="timetable__what">
                <strong>{s.title}</strong>
                <span>Doors {formatTime(s.start)} · {s.blurb}</span>
              </span>
              <a className="button button--small" href={`#/book/${s.id}`} aria-label={`Book ${s.title}, ${formatDate(s.start)}`}>Book</a>
            </li>
          ))}
        </ol>
      </FadeContent>

      <FadeContent as="section" className="page pillars" aria-label="What we do">
        <article>
          <h2>The 16-inch</h2>
          <p>A 406 mm Dobsonian built by members in 1994, under a dome that still turns by hand. Saturn’s rings, the Orion Nebula and globular clusters are the usual crowd-pleasers.</p>
        </article>
        <article>
          <h2>Cloudy? Still worth it</h2>
          <p>If the sky is cloudy, we run a live tour of the sky in the warm room instead, using the same chart as this website. Your ticket is valid for any other evening this season.</p>
        </article>
        <article>
          <h2>Schools</h2>
          <p>Curriculum-linked workshops for Year 1 to Year 9, by day in the planetarium room and by night for after-school clubs. <a href="#/schools">Plan a school visit</a>.</p>
        </article>
      </FadeContent>
    </>
  )
}
