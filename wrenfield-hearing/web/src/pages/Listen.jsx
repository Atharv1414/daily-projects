import { useEffect, useState } from 'react'
import Audiogram from '../components/Audiogram.jsx'
import Sentence from '../components/Sentence.jsx'
import { EXAMPLES, plain, readChart, ROOMS, SENTENCES, writeChart } from '../lib/hearing.js'
import { EVERYDAY, play } from '../lib/sounds.js'

const same = (a, b) => writeChart(a) === writeChart(b)

export default function Listen() {
  const [charts, setCharts] = useState(() => readChart(window.location.hash) ?? EXAMPLES.sixty)
  const [sentence, setSentence] = useState('fish')
  const [room, setRoom] = useState('quiet')
  const [distance, setDistance] = useState(1)
  const [note, setNote] = useState('')
  const place = { room, distance }

  const change = (next) => {
    setCharts(next)
    window.history.replaceState({}, '', `#${writeChart(next)}`)
  }
  useEffect(() => {
    const onHash = () => {
      const next = readChart(window.location.hash)
      if (next) setCharts(next)
    }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const better = charts.right.map((v, i) => Math.min(v, charts.left[i]))
  const listen = (name, chart) => {
    setNote(play(name, chart) ? '' : 'This browser can’t play the sounds, but the chart still works.')
  }
  const share = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href)
      setNote('Link copied. It holds the chart itself, so only send it to people you want to see it.')
    } catch {
      setNote('Copying was blocked. The address of this page is the link.')
    }
  }

  return (
    <div className="listen">
      <header className="page-head">
        <h1>Read your chart</h1>
        <p>
          If you have had a hearing test, copy your chart here: circles for the right ear, crosses for the left. If not, start from
          an example. This explains a chart. It can’t test your hearing.
        </p>
      </header>

      <div className="listen__chart">
        <div className="examples" role="group" aria-label="Example charts">
          {Object.entries(EXAMPLES).map(([key, e]) => (
            <button type="button" key={key} aria-pressed={same(charts, e)} onClick={() => change({ right: e.right, left: e.left })}>{e.name}</button>
          ))}
        </div>
        <Audiogram charts={charts} onChange={change} place={place} />
        <p className="key">
          <span className="key__right">Right ear</span> <span className="key__left">Left ear</span> Drag a point, or focus it and use the arrow keys.
          Letters mark where each speech sound sits. Thin letters are out of reach.
        </p>
      </div>

      <div className="listen__words">
        <Sentence words={SENTENCES[sentence]} charts={[charts.right, charts.left]} place={place} />
        <div className="listen__controls">
          <label>Sentence
            <select value={sentence} onChange={(e) => setSentence(e.target.value)}>
              {Object.entries(SENTENCES).map(([key, words]) => <option key={key} value={key}>{plain(words)}</option>)}
            </select>
          </label>
          <label>Where you are
            <select value={room} onChange={(e) => setRoom(e.target.value)}>
              {Object.entries(ROOMS).map(([key, r]) => <option key={key} value={key}>{r.name}</option>)}
            </select>
          </label>
          <label className="range">
            <span>Said from <b>{distance} {distance === 1 ? 'metre' : 'metres'}</b> away</span>
            <input type="range" min="1" max="6" value={distance} onChange={(e) => setDistance(Number(e.target.value))} />
          </label>
        </div>

        <h2>Everyday sounds through this chart</h2>
        <ul className="everyday">
          {Object.entries(EVERYDAY).map(([key, s]) => (
            <li key={key}>
              <div><strong>{s.name}</strong><span>{s.where}</span></div>
              <button type="button" className="quiet" onClick={() => listen(key, [0, 0, 0, 0, 0, 0])} aria-label={`${s.name}, as it is`}>As it is</button>
              <button type="button" className="quiet" onClick={() => listen(key, better)} aria-label={`${s.name}, through the chart`}>Through the chart</button>
            </li>
          ))}
        </ul>
        <p className="actions"><button type="button" className="quiet" onClick={share}>Copy a link to this chart</button></p>
        <p role="status" className="note">{note}</p>
        <p className="note">Your chart stays in this page’s address after the # sign. Browsers don’t send that part to any website, including ours.</p>
      </div>
    </div>
  )
}
