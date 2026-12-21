import { useEffect, useReducer, useRef, useState } from 'react'
import Case, { nameOf } from '../components/Case.jsx'
import { Metal } from '../components/Metal.jsx'
import { bench, holds, start } from '../lib/bench.js'
import { emptyLines, readJob, writeJob } from '../lib/forme.js'
import { WIDEST_GAP, widestGap } from '../lib/justify.js'
import { buildHash, go, replaceQuery } from '../lib/router.js'
import { MEASURE, fromText, hasType, isSort, isSpace, lineWidth, points, readLine, slackOf } from '../lib/type.js'

const EXAMPLE = 'Good~3type~3is~3like~3good~3bread|made~3slowly,~3by~3hand,|and~3best~3shared.'

function Gauge({ line }) {
  const slack = slackOf(line)
  const state = !line.length ? 'Empty' : slack === 0 ? 'Tight' : `${points(slack)} to fill`
  const wide = widestGap(line) > WIDEST_GAP
  return (
    <div className={slack === 0 ? 'gauge is-tight' : 'gauge'}>
      <div className="gauge__bar" aria-hidden="true"><span style={{ width: `${(100 * lineWidth(line)) / MEASURE}%` }} /></div>
      <p><b>{state}</b>{wide && ' There is a hole between two words. Add a word, or centre the line.'}</p>
    </div>
  )
}

export default function Bench({ query }) {
  const [first] = useState(() => readJob(query))
  const [state, dispatch] = useReducer(bench, first.lines, start)
  const [plain, setPlain] = useState(false)
  const stick = useRef(null)
  const { lines, at, caret, say, pied } = state
  const line = lines[at]

  // The address follows the stick. When it changes for any other reason (Back, a pasted link), the stick follows it.
  const wanted = query.l ?? ''
  const seen = useRef(wanted)
  useEffect(() => {
    const job = writeJob({ ...first, lines })
    seen.current = job.l ?? ''
    replaceQuery('/bench', job)
  }, [first, lines])
  useEffect(() => {
    if (seen.current === wanted) return
    seen.current = wanted
    dispatch({ type: 'load', lines: readJob({ l: wanted }).lines })
  }, [wanted])

  function onKeyDown(e) {
    if (e.altKey || ((e.ctrlKey || e.metaKey) && e.key !== 'z')) return
    const act = {
      Backspace: { type: 'back' },
      Delete: { type: 'delete' },
      ArrowLeft: { type: 'move', by: -1 },
      ArrowRight: { type: 'move', by: 1 },
      Home: { type: 'move', to: 0 },
      End: { type: 'move', to: line.length },
      ArrowUp: { type: 'line', at: plain ? at - 1 : at + 1 },
      ArrowDown: { type: 'line', at: plain ? at + 1 : at - 1 },
      Enter: { type: 'line', at: at + 1 },
      ' ': { type: 'put', token: '~3' },
    }[e.key] ?? (e.ctrlKey || e.metaKey ? { type: 'undo' } : e.key.length === 1 ? { type: 'put', token: fromText(e.key)[0] ?? e.key } : null)
    if (!act) return
    e.preventDefault()
    dispatch(act)
  }

  function pickLine(i, e) {
    const box = e.currentTarget.querySelector('.metal__bed').getBoundingClientRect()
    const x = ((e.clientX - box.left) / box.width) * MEASURE
    let pos = 0
    let along = 0
    for (const token of lines[i]) {
      const width = lineWidth([token])
      if (along + width / 2 > x) break
      along += width
      pos += 1
    }
    dispatch({ type: 'line', at: i, caret: pos })
    stick.current.focus()
  }

  function lift() {
    if (holds(lines)) go('/proof', writeJob({ ...first, lines }))
    else dispatch({ type: 'lift' })
  }

  const spoken = line.length ? line.map((t) => (isSpace(t) ? nameOf(t) : t)).join(isSort(line[0]) ? '' : ' ') : 'empty'

  return (
    <div className="bench">
      <header className="page-head">
        <h1 tabIndex={-1}>The bench</h1>
        <p>Pick letters from the case, or click the stick and type. Fill every line until it is tight, then lift the type out and print it.</p>
      </header>

      <div className="bench__stick">
        <div
          ref={stick} className="stick" role="textbox" tabIndex={0} aria-multiline="false" aria-describedby="stick-help"
          aria-label={`Composing stick, line ${at + 1} of ${lines.length}`} onKeyDown={onKeyDown}
        >
          <span className="visually-hidden">{spoken}</span>
          <Metal lines={lines} at={at} caret={caret} pied={pied} plain={plain} onPick={pickLine} label={`Line ${at + 1} reads: ${readLine(line) || 'nothing yet'}`} />
        </div>
        <p id="stick-help" className="visually-hidden">Type to add letters. Left and right move along the line, up and down change line.</p>
        <div className="bench__under">
          <div className="tabs" role="group" aria-label="Line">
            {lines.map((l, i) => (
              <button key={i} type="button" aria-pressed={i === at} onClick={() => dispatch({ type: 'line', at: i })}>
                <span className="visually-hidden">Line </span>{i + 1}<span className={!hasType(l) ? 'dot' : slackOf(l) === 0 ? 'dot is-tight' : 'dot is-loose'} />
                <span className="visually-hidden">{!hasType(l) ? 'empty' : slackOf(l) === 0 ? 'tight' : 'loose'}</span>
              </button>
            ))}
          </div>
          <Gauge line={line} />
          <button type="button" className="button button--plain button--small" aria-pressed={plain} onClick={() => setPlain(!plain)}>{plain ? 'Show it as it really is' : 'Turn it the right way up'}</button>
        </div>
        <p className={pied === null ? 'say' : 'say say--pie'} role="status">{say}</p>
      </div>

      <div className="bench__tools">
        <div className="tool-set" role="group" aria-label="Fill this line">
          <span aria-hidden="true">Fill this line</span>
          <button type="button" onClick={() => dispatch({ type: 'fill', how: 'left' })}>at the end</button>
          <button type="button" onClick={() => dispatch({ type: 'fill', how: 'centre' })}>both ends</button>
          <button type="button" onClick={() => dispatch({ type: 'fill', how: 'spread' })}>between words</button>
        </div>
        <div className="tool-set" role="group" aria-label="Correct">
          <button type="button" onClick={() => dispatch({ type: 'back' })}>Take one out</button>
          <button type="button" onClick={() => dispatch({ type: 'clear' })}>Empty the line</button>
          <button type="button" onClick={() => dispatch({ type: 'undo' })} disabled={!state.past.length}>Undo</button>
        </div>
        {pied !== null
          ? <button type="button" className="button" onClick={() => dispatch({ type: 'pick-up' })}>Pick it all up</button>
          : <button type="button" className="button" onClick={lift}>Lift it out</button>}
      </div>

      <Case lines={lines} onPick={(token) => dispatch({ type: 'put', token })} />
      <p className="bench__more">
        Stuck for words? <a href={buildHash('/bench', { l: EXAMPLE })} onClick={(e) => { e.preventDefault(); dispatch({ type: 'load', lines: readJob({ l: EXAMPLE }).lines, say: 'Three lines set for you. None of them is tight yet.' }) }}>Set an example for me</a>, or <button type="button" className="link" onClick={() => dispatch({ type: 'load', lines: emptyLines(), say: 'All the type is back in the case.' })}>put everything back</button>.
      </p>
    </div>
  )
}
