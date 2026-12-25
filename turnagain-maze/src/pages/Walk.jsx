import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Level from '../components/Level.jsx'
import MazePlan from '../components/MazePlan.jsx'
import { Link, useRouter } from '../lib/router.jsx'
import { useNow } from '../lib/useNow.js'
import { mazeOn } from '../maze/day.js'
import { ENTRANCE } from '../maze/geometry.js'
import { shortestRoute } from '../maze/solve.js'
import { advance, decodeWalk, describe, encodeWalk, isDone, seenFrom, towards } from '../maze/walk.js'
import { isDate, longDate, openDays } from '../visit/calendar.js'

const KEYS = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', w: 'up', s: 'down', a: 'left', d: 'right' }
const PAD = [['up', '↑', 'Up'], ['left', '←', 'Left'], ['right', '→', 'Right'], ['down', '↓', 'Down']]
const HINT_STEPS = 6

export default function Walk() {
  const { params } = useRouter()
  const now = useNow()
  const date = isDate(params.get('date')) ? params.get('date') : openDays(now, 1)[0]
  // A new day is a new walk, so everything about the walk starts again with it.
  return <Walking key={`${date} ${params.get('walk') ?? ''}`} date={date} shared={params.get('walk')} />
}

function Walking({ date, shared }) {
  const maze = mazeOn(date)
  const sharedPath = useMemo(() => (shared ? decodeWalk(maze.ways, shared) : null), [maze, shared])
  const [path, setPath] = useState(() => sharedPath ?? [ENTRANCE])
  const [above, setAbove] = useState(false)
  const [stride, setStride] = useState(true)
  const [hint, setHint] = useState([])
  const [hints, setHints] = useState(0)
  const [bump, setBump] = useState('')
  const board = useRef(null)
  const done = isDone(path)
  const here = path.at(-1)

  const goTo = useCallback((next) => {
    setHint([])
    setBump('')
    setPath((current) => advance(maze.ways, current, next, stride))
  }, [maze, stride])

  const press = useCallback((arrow) => {
    const next = towards(maze.ways, here, arrow)
    if (next === null) setBump(`Hedge ${arrow === 'up' ? 'above' : arrow === 'down' ? 'below' : `to the ${arrow}`}.`)
    else goTo(next)
  }, [maze, here, goTo])

  useEffect(() => {
    if (done) return undefined
    const onKey = (event) => {
      const arrow = KEYS[event.key]
      const inBoard = board.current?.contains(document.activeElement) || document.activeElement === document.body || document.activeElement?.id === 'main'
      if (!arrow || !inBoard || event.metaKey || event.ctrlKey || event.altKey) return
      event.preventDefault()
      press(arrow)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [press, done])

  const seen = useMemo(() => (above || done ? undefined : seenFrom(maze.ways, path)), [above, done, maze, path])
  const ask = () => {
    setHint(shortestRoute(maze.ways, here).slice(0, HINT_STEPS + 1))
    setHints(hints + 1)
  }
  const restart = () => {
    setPath([ENTRANCE])
    setHint([])
    setHints(0)
    setBump('')
  }

  return (
    <div className="walk">
      <header className="walk__head">
        <h1>{sharedPath && done ? 'Somebody found the mound' : done ? 'You found the mound' : 'Walk the maze'}</h1>
        <p>{longDate(date)} <Level level={maze.level} /></p>
      </header>
      {shared && !sharedPath && <p className="notice">That shared walk goes through a hedge, so here is the maze from the start.</p>}

      <div className="walk__board" ref={board} tabIndex={done ? undefined : 0} role={done ? undefined : 'application'} aria-label={done ? undefined : 'Maze. Use the arrow keys to walk.'}>
        <MazePlan
          maze={maze}
          seen={seen}
          at={done ? undefined : here}
          onPick={done ? undefined : goTo}
          label={done ? `Your walk of ${path.length - 1} steps, and the shortest one of ${maze.steps}.` : undefined}
          routes={done
            ? [{ name: 'finished', cells: path }, { name: 'short', cells: maze.route }]
            : [{ name: 'walked', cells: path }, ...(hint.length > 1 ? [{ name: 'hint', cells: hint }] : [])]}
        />
      </div>

      <div className="walk__side">
        <p className="walk__status" role="status">
          {bump && <strong>{bump} </strong>}
          {sharedPath && done ? `This walk took ${path.length - 1} steps.` : describe(maze.ways, path)}
        </p>
        {done ? (
          <Result maze={maze} path={path} hints={hints} shared={Boolean(sharedPath)} onRestart={restart} />
        ) : (
          <>
            <div className="pad" role="group" aria-label="Walk">
              {PAD.map(([arrow, sign, name]) => (
                <button key={arrow} type="button" className={`pad__${arrow}`} aria-label={name} onClick={() => press(arrow)}>{sign}</button>
              ))}
            </div>
            <p className="quiet">Use the arrow keys, these buttons, or tap the path next to you.</p>
            <div className="walk__options">
              <label className="check"><input type="checkbox" checked={stride} onChange={(e) => setStride(e.target.checked)} /> Keep walking until there is a choice</label>
              <label className="check"><input type="checkbox" checked={above} onChange={(e) => setAbove(e.target.checked)} /> See it all from above</label>
            </div>
            <p className="actions">
              <button type="button" className="button button--plain" onClick={ask}>Ask the keeper</button>
              <button type="button" className="link" onClick={restart}>Start again</button>
            </p>
          </>
        )}
      </div>
    </div>
  )
}

function Result({ maze, path, hints, shared, onRestart }) {
  const { go } = useRouter()
  const [copied, setCopied] = useState('')
  const steps = path.length - 1
  const link = `/walk?date=${maze.date}&walk=${encodeWalk(path)}`
  const extra = steps - maze.steps

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(window.location.origin + link)
      setCopied('Link copied.')
    } catch {
      go(link, { replace: true })
      setCopied('The link is now in the address bar.')
    }
  }

  return (
    <div className="result">
      <table>
        <caption className="visually-hidden">Ways to the mound compared</caption>
        <tbody>
          <tr><th scope="row"><i className="key__walked" /> {shared ? 'This walk' : 'You'}</th><td>{steps} steps</td></tr>
          <tr><th scope="row"><i className="key__short" /> Shortest</th><td>{maze.steps} steps</td></tr>
          <tr><th scope="row">Right hand on the hedge</th><td>{maze.rightHand ? `${maze.rightHand.length - 1} steps` : 'never arrives'}</td></tr>
          <tr><th scope="row">Turning at random</th><td>{maze.randomSteps.toLocaleString('en-GB')} on average</td></tr>
        </tbody>
      </table>
      <p>
        {extra === 0 ? 'Not one step wasted. The keeper would like a word.' : `${extra} more than needed.`}
        {hints > 0 && ` You asked the keeper ${hints === 1 ? 'once' : `${hints} times`}.`}
      </p>
      <p className="actions">
        <button type="button" className="button" onClick={copy}>Copy a link to this walk</button>
        <button type="button" className="link" onClick={shared ? () => go(`/walk?date=${maze.date}`) : onRestart}>{shared ? 'Try it yourself' : 'Walk it again'}</button>
      </p>
      <p role="status">{copied}</p>
      <p><Link to={`/book?date=${maze.date}`}>Come and do it with real mud</Link></p>
    </div>
  )
}
