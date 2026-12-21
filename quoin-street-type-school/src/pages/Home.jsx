import { useState } from 'react'
import CountUp from '../components/bits/CountUp.jsx'
import FadeContent from '../components/bits/FadeContent.jsx'
import { Metal, Print } from '../components/Metal.jsx'
import { COURSES, readBookings, sessions, shortDay, ukToday } from '../lib/classes.js'
import { INKS, setName, writeLines } from '../lib/forme.js'
import { rangeLeft } from '../lib/justify.js'
import { buildHash } from '../lib/router.js'
import { TOTAL_SORTS, lineWidth, readLine } from '../lib/type.js'

const JOBS = [
  ['Set', 'Pick the letters out of the case and stand them in the stick, upside down, left to right.'],
  ['Fill', 'Pack the line with slips of metal until it is tight. This is most of the job, and nobody tells you.'],
  ['Lift', 'Squeeze four lines of loose metal between your fingers and carry them across the room.'],
  ['Pull', 'Ink, paper, handle. Turn the sheet over. That is the good bit.'],
]
const WORDS = [
  ['Upper case', 'Capitals were kept in the case at the top of the stand. The small letters lived in the one below.'],
  ['Leading', 'Strips of lead between the lines. Your word processor still counts them in points.'],
  ['Out of sorts', 'Each letter is a sort, and there are only so many in the case. Printers claim this one. Dictionaries are less sure.'],
  ['Mind your p’s and q’s', 'Upside down in the stick, a p is a b and a d is a q. Nobody can prove that is where it comes from, but try it.'],
]

export default function Home() {
  const [name, setTheName] = useState('Ottilie')
  const [printed, setPrinted] = useState(false)
  const line = setName(name)
  const measure = Math.max(480, lineWidth(line))
  const said = readLine(line)
  const today = ukToday()
  const next = COURSES.map((course) => ({ course, first: sessions(course, today, readBookings()).find((s) => s.left > 0) }))
    .filter((n) => n.first).sort((a, b) => a.first.day.localeCompare(b.first.day)).slice(0, 3)

  return (
    <>
      <section className="hero">
        <h1 tabIndex={-1}><span>Set it backwards.</span> <span className="hero__block">Read it forwards.</span></h1>
        <p className="hero__lead">Quoin Street teaches people to print with metal type: one letter at a time, by hand, on machines older than anybody in the room.</p>
        <div className="hero__try">
          <div className="hero__ask">
            <label htmlFor="name">Try it with your name</label>
            <input id="name" value={name} maxLength={18} autoComplete="off" spellCheck="false" onChange={(e) => setTheName(e.target.value)} />
            <div className="switch" role="group" aria-label="Show your name as">
              <button type="button" aria-pressed={!printed} onClick={() => setPrinted(false)}>In metal</button>
              <button type="button" aria-pressed={printed} onClick={() => setPrinted(true)}>Printed</button>
            </div>
          </div>
          <div className={printed ? 'hero__stage is-printed' : 'hero__stage'}>
            {printed
              ? <Print id="hero" lines={[line]} measure={measure} pad={60} ink={INKS.blue.hex} label={`Printed: ${said}`} />
              : <Metal lines={[line]} measure={measure} label={`Metal type, upside down: ${said}`} />}
          </div>
          <a className="button" href={buildHash('/bench', { l: line.length ? writeLines([rangeLeft(line)]) : undefined })}>Take it to the bench</a>
        </div>
      </section>

      <section className="jobs" aria-labelledby="jobs">
        <h2 id="jobs">What you do in your first hour</h2>
        <ol>
          {JOBS.map(([verb, text]) => <li key={verb}><h3>{verb}</h3><p>{text}</p></li>)}
        </ol>
      </section>

      <FadeContent as="section" className="count" aria-labelledby="count">
        <h2 id="count"><CountUp to={TOTAL_SORTS} /> pieces of type in our practice case, and only fourteen of them are an e</h2>
        <p>The online bench holds the same case. Use up the letters and you are out, exactly as you would be here. Leave a line half a point short and it falls on the floor.</p>
        <a className="button button--plain" href="#/practice">Learn where they live</a>
      </FadeContent>

      <section className="words" aria-labelledby="words">
        <h2 id="words">You already speak a little printer</h2>
        <dl>{WORDS.map(([word, text]) => <div key={word}><dt>{word}</dt><dd>{text}</dd></div>)}</dl>
      </section>

      <section className="soon" aria-labelledby="soon">
        <h2 id="soon">Next at the school</h2>
        <ul>
          {next.map(({ course, first }) => (
            <li key={course.id}>
              <a href={buildHash('/book', { class: course.id, day: first.day })}>
                <span className="soon__day">{shortDay(first.day)}</span>
                <span className="soon__name">{course.name}</span>
                <span className="soon__line">{course.line}</span>
                <span className="soon__left">{first.left === 1 ? '1 place' : `${first.left} places`} left, £{course.price}</span>
              </a>
            </li>
          ))}
        </ul>
        <a className="soon__all" href="#/classes">See every class</a>
      </section>
    </>
  )
}
