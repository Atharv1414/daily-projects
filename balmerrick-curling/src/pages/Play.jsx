import { useMemo, useState } from 'react'
import Bench from '../components/Bench.jsx'
import Sheet from '../components/Sheet.jsx'
import ShotMap from '../components/ShotMap.jsx'
import { FIRST_SHOT, readShot, writeShot } from '../ice/shot.js'
import { situation, SITUATIONS } from '../ice/situations.js'
import { broomWords, weightWords } from '../ice/words.js'
import { Link, useRouter } from '../lib/router.jsx'
import { useSkip } from '../lib/useSkip.js'

const KEY = 'balmerrick-made'
const load = () => {
  try {
    const saved = JSON.parse(window.localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(saved) ? saved.filter((slug) => SITUATIONS.some((s) => s.slug === slug)) : []
  } catch {
    return []
  }
}

export default function Play() {
  const { params, go } = useRouter()
  const set = situation(params.get('s'))
  const shot = useMemo(() => readShot(params, FIRST_SHOT), [params])
  const [made, setMade] = useState(load)
  const { answer, thinking, ask } = useSkip()
  const current = answer && answer.slug === set.slug && answer.sweep === shot.sweep ? answer : null
  const change = (next) => go(writeShot(next, { s: set.slug }), { replace: true })
  const remember = (slug) => {
    const next = [...new Set([...made, slug])]
    setMade(next)
    try {
      window.localStorage.setItem(KEY, JSON.stringify(next))
    } catch {
      // Storage can be switched off. The ticks then last until the page is closed.
    }
  }

  return (
    <div className="play">
      <nav className="cards" aria-label="Situations">
        <ul>
          {SITUATIONS.map((s) => (
            <li key={s.slug}>
              <Link to={`/play?s=${s.slug}`} aria-label={`${s.name}${made.includes(s.slug) ? ', made' : ''}`} aria-current={s.slug === set.slug ? 'true' : undefined}>
                <Sheet stones={s.stones} size={2} label={`${s.stones.length} stones`} />
                <span>{s.name}{made.includes(s.slug) && <b> Made</b>}</span>
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      <Bench
        key={set.slug} set={set} shot={shot} onShot={change} onMade={remember}
        aside={<button type="button" className="button" disabled={thinking} onClick={() => ask(set, shot.sweep)}>{thinking ? 'The skip is thinking' : 'Ask the skip'}</button>}
      >
        <h1>{set.name}</h1>
        <p className="lead">{set.brief}</p>
        <p>You need <strong>{set.want === 1 ? 'one point' : `${set.want} points`}</strong>. Copy the address to send somebody this exact shot.</p>
      </Bench>
      <section className="skip-says" aria-live="polite">
        {!current && <p className="skip-says__empty">Stuck? The skip will throw all 1,196 shots in their head and call the one most likely to work for a club player, not the one that looks best.</p>}
        {current && (
          <>
            <div>
              <h2>The skip’s call</h2>
              {current.call ? (
                <>
                  <p className="skip-says__odds"><strong>{Math.round(current.call.made * 100)}</strong> in 100</p>
                  <p>is how often a decent club player would make it, allowing for an ordinary wobble in line and weight.</p>
                  <dl className="call">
                    <div><dt>Broom</dt><dd>{broomWords(current.call.broom)}</dd></div>
                    <div><dt>Weight</dt><dd>{weightWords(current.call.speed)}</dd></div>
                    <div><dt>Turn</dt><dd>{current.call.turn === 'in' ? 'Clockwise' : 'Anticlockwise'}</dd></div>
                  </dl>
                  <button type="button" className="button button--solid" onClick={() => change({ ...shot, broom: current.call.broom, speed: current.call.speed, turn: current.call.turn })}>Set up this shot</button>
                </>
              ) : <p>Nothing makes this with that much sweeping. Change the sweeping and ask again.</p>}
            </div>
            <ShotMap map={current.maps[shot.turn]} shot={shot} want={set.want} onPick={(p) => change({ ...shot, ...p })} />
          </>
        )}
      </section>
    </div>
  )
}
