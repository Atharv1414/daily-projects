import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { CODES, createBell, FINISHED, meaning, readTaps, schedule } from '../box/bells.js'

export default function Bells() {
  const bell = useMemo(() => createBell(), [])
  const [taps, setTaps] = useState([])
  const [done, setDone] = useState(false)
  const [question, setQuestion] = useState(null)
  const [beat, setBeat] = useState(0)
  const timers = useRef([])

  const stop = useCallback(() => {
    timers.current.forEach(clearTimeout)
    timers.current = []
  }, [])
  useEffect(() => stop, [stop])

  const tap = () => {
    bell.ring()
    setBeat((b) => b + 1)
    stop()
    const now = performance.now()
    setTaps((t) => (done ? [now] : [...t, now].slice(-24)))
    setDone(false)
    timers.current = [setTimeout(() => setDone(true), FINISHED)]
  }

  const play = (code) => {
    stop()
    setTaps([])
    setDone(false)
    for (const at of schedule(code)) {
      bell.ring(at)
      // The bell on the page moves with the sound, so the code can be read without hearing it.
      timers.current.push(setTimeout(() => setBeat((b) => b + 1), at))
    }
  }

  const ask = () => {
    const others = CODES.filter((c) => c.code !== question?.code)
    const { code } = others[Math.floor(Math.random() * others.length)]
    setQuestion({ code, guess: null })
    play(code)
  }

  const code = readTaps(taps)
  const found = meaning(code)
  let heard = 'Tap the bell. Leave a short gap to start a new group.'
  if (taps.length > 0 && !done) heard = `${code} …`
  else if (done) heard = found ? `${code}: ${found.means}` : `${code} is not in the book. The next box will ask you to repeat it.`

  return (
    <section className="page page--wide">
      <h1>Talking in bells</h1>
      <p className="lead">Before telephones, one box told the next what was coming by ringing a bell in its room. The habit outlasted the telephone, because a bell cannot be misheard as a different word.</p>

      <div className="bells">
        <div className="bells__tap">
          <button type="button" className="bell" onClick={tap} aria-label="Tap the bell">
            <svg viewBox="0 0 120 120" aria-hidden="true" key={beat} className={beat ? 'bell__svg bell__svg--rung' : 'bell__svg'}>
              <path className="bell__base" d="M22 104H98V112H22ZM54 78H66V104H54Z" />
              <path className="bell__dome" d="M16 78A44 44 0 0 1 104 78Z" />
              <path className="bell__shine" d="M32 66A31 31 0 0 1 56 45" />
              <circle className="bell__nut" cx="60" cy="31" r="5" />
            </svg>
          </button>
          <p className="bells__heard" role="status">{heard}</p>
        </div>
        <div className="bells__quiz">
          <h2>Which one was that?</h2>
          <p><button type="button" className="button button--solid" onClick={ask}>{question ? 'Ring me another' : 'Ring me a code'}</button>{question && <> <button type="button" className="button" onClick={() => play(question.code)}>Again, slowly</button></>}</p>
          {question && (
            <>
              <label htmlFor="guess">What did it say?</label>
              <select id="guess" value={question.guess ?? ''} onChange={(e) => setQuestion({ ...question, guess: e.target.value })}>
                <option value="" disabled>Choose a meaning</option>
                {CODES.map((c) => <option key={c.code} value={c.code}>{c.means}</option>)}
              </select>
              <p role="status">{question.guess && (question.guess === question.code ? `Yes. ${question.code}.` : `Not that one: that would be ${question.guess}. Listen again.`)}</p>
            </>
          )}
        </div>
      </div>

      <h2>The book of codes</h2>
      <ul className="codes">
        {CODES.map((c) => (
          <li key={c.code}>
            <button type="button" className="codes__code" onClick={() => play(c.code)} aria-label={`Ring ${c.code}, ${c.means}`}>{c.code}</button>
            <div><b>{c.means}</b><p>{c.when}</p></div>
          </li>
        ))}
      </ul>
    </section>
  )
}
