import { useMemo, useState } from 'react'
import { LIMITS, SWEEPS } from '../ice/shot.js'
import { score, trace } from '../ice/stones.js'
import { broomWords, pointsWords, positionWords, resultWords, weightWords } from '../ice/words.js'
import { useReducedMotion } from '../lib/useReducedMotion.js'
import { useThrow } from '../lib/useThrow.js'
import Sheet from './Sheet.jsx'

const TURNS = [['in', 'Clockwise', 'bends down the picture'], ['out', 'Anticlockwise', 'bends up the picture']]

/** The ice, the controls and the result. Home and the practice page both use it. */
export default function Bench({ set, shot, onShot, onMade, children, aside }) {
  const reduced = useReducedMotion()
  const [showPath, setShowPath] = useState(true)
  const { view, running, start, sweepNow, clear } = useThrow({
    reduced,
    onDone: (world) => {
      const { side, points } = score(world.stones)
      if (side === 'red' && points >= set.want) onMade?.(set.slug)
    },
  })
  const path = useMemo(() => (showPath ? trace(set.stones, shot).points : null), [showPath, set, shot])
  const finished = view?.done
  const stones = view?.stones ?? set.stones
  const outcome = finished ? score(view.stones) : null
  const made = outcome?.side === 'red' && outcome.points >= set.want

  const change = (part) => {
    clear()
    onShot({ ...shot, ...part })
  }
  const sheetLabel = `The rings from above. ${positionWords(stones)}`

  return (
    <div className="bench">
      <div className="bench__words">{children}</div>
      <div className="bench__ice">
        <Sheet
          view="house" stones={stones} time={view?.time} path={view && !finished ? null : path} sweeping={view?.swept}
          broom={view ? null : shot.broom} onAim={running ? undefined : (broom) => change({ broom })} label={sheetLabel}
        />
        <Sheet view="whole" className="bench__strip" size={1.5} stones={stones} time={view?.time} path={view && !finished ? null : path} label="The whole sheet, 28 metres from the throwing line to the middle of the rings." />
        <p className={`bench__result ${finished ? (made ? 'bench__result--made' : 'bench__result--missed') : ''}`} role="status">
          {finished && <><strong>{made ? 'Made it.' : 'Missed.'}</strong> {resultWords(view)}</>}
          {running && 'On its way. Sweep to carry it further and keep it straighter.'}
          {!view && <>As it stands: {pointsWords(score(set.stones))}. You are red, with one stone to come.</>}
        </p>
      </div>
      <form className="bench__controls" onSubmit={(e) => { e.preventDefault(); start(set.stones, shot) }}>
        <label className="dial">
          <span className="dial__name">Broom</span>
          <input type="range" min={LIMITS.broom[0]} max={LIMITS.broom[1]} step="0.05" value={shot.broom} disabled={running} aria-valuetext={broomWords(shot.broom)} onChange={(e) => change({ broom: Number(e.target.value) })} />
          <span className="dial__value">{broomWords(shot.broom)}</span>
        </label>
        <label className="dial">
          <span className="dial__name">Weight</span>
          <input type="range" min={LIMITS.speed[0]} max={LIMITS.speed[1]} step="0.025" value={shot.speed} disabled={running} aria-valuetext={weightWords(shot.speed)} onChange={(e) => change({ speed: Number(e.target.value) })} />
          <span className="dial__value">{weightWords(shot.speed)}</span>
        </label>
        <fieldset className="picks" disabled={running}>
          <legend>Turn of the handle</legend>
          {TURNS.map(([id, name, does]) => (
            <label key={id} className="pick"><input type="radio" name="turn" checked={shot.turn === id} onChange={() => change({ turn: id })} /><span>{name}<small>{does}</small></span></label>
          ))}
        </fieldset>
        <fieldset className="picks" disabled={running}>
          <legend>Sweeping</legend>
          {SWEEPS.map(([n, name]) => (
            <label key={n} className="pick"><input type="radio" name="sweep" checked={shot.sweep === n} onChange={() => change({ sweep: n })} /><span>{name}</span></label>
          ))}
        </fieldset>
        <div className="bench__go">
          {running
            ? <button type="button" className="button button--throw" onClick={sweepNow} disabled={view.swept}>{view.swept ? 'Sweeping' : 'Sweep!'}</button>
            : <button type="submit" className="button button--throw">{finished ? 'Throw again' : 'Throw the stone'}</button>}
          {aside}
          <label className="tick"><input type="checkbox" checked={showPath} onChange={(e) => setShowPath(e.target.checked)} />Show the path first</label>
        </div>
      </form>
    </div>
  )
}
