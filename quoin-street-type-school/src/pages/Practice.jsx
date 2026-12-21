import { useState } from 'react'
import Case from '../components/Case.jsx'
import { Sort } from '../components/Metal.jsx'
import { LOOKS_LIKE, ROUNDS, flipDrill, keepBest, layDrill, readBest, verdict } from '../lib/practice.js'
import { setQuery } from '../lib/router.js'

function Score({ drill, right, best, onAgain }) {
  return (
    <div className="score">
      <p className="score__number"><b>{right}</b> out of {ROUNDS}</p>
      <p>{verdict(right)} {right >= best ? 'That is your best so far.' : `Your best is ${best}.`}</p>
      <button type="button" className="button" onClick={onAgain}>{drill === 'lay' ? 'Ten more letters' : 'Ten more sorts'}</button>
    </div>
  )
}

function Drill({ kind, onBest, best }) {
  const [asked, setAsked] = useState(() => (kind === 'lay' ? layDrill() : flipDrill()))
  const [round, setRound] = useState(0)
  const [right, setRight] = useState(0)
  const [last, setLast] = useState(null)
  const target = asked[round]
  const done = round === ROUNDS

  function answer(choice) {
    if (done) return
    const ok = choice === target
    const score = right + (ok ? 1 : 0)
    setLast({ ok, target, choice })
    setRight(score)
    setRound(round + 1)
    if (round + 1 === ROUNDS) onBest(kind, score)
  }
  function again() {
    setAsked(kind === 'lay' ? layDrill() : flipDrill())
    setRound(0)
    setRight(0)
    setLast(null)
  }

  const reply = last && (last.ok ? `Yes, that was ${last.target}.` : kind === 'lay' ? `No. The ${last.target} box is marked now.` : `No, that was ${last.target}. In the stick it looks like ${LOOKS_LIKE[last.target]}.`)
  const marks = last ? { [last.target]: 'right', ...(last.ok ? {} : { [last.choice]: 'wrong' }) } : {}

  return (
    <div className="drill">
      <div className="drill__ask">
        <p className="drill__round">{done ? 'Finished' : `${round + 1} of ${ROUNDS}`}</p>
        {done ? <Score drill={kind} right={right} best={best} onAgain={again} />
          : kind === 'lay' ? <p className="drill__letter">Find <b>{target}</b></p>
            : <><Sort token={target} label={`A sort in the stick. It looks like ${LOOKS_LIKE[target]}.`} /><p className="drill__q">Which letter will this print?</p></>}
        <p className="say" role="status">{reply}</p>
      </div>
      {kind === 'lay'
        ? <Case blind={!done} upper={false} marks={marks} onPick={answer} />
        : !done && (
          <div className="keys" role="group" aria-label="Your answer">
            {Object.keys(LOOKS_LIKE).map((l) => <button key={l} type="button" onClick={() => answer(l)}>{l}</button>)}
          </div>
        )}
    </div>
  )
}

export default function Practice({ query }) {
  const kind = query.drill === 'flip' ? 'flip' : 'lay'
  const [best, setBest] = useState(readBest)
  return (
    <>
      <header className="page-head">
        <h1 tabIndex={-1}>Learn the case</h1>
        <p>No box in a type case has a label. The big ones hold the letters you need most, and after a week or so your hand goes to them without you.</p>
        <div className="switch" role="group" aria-label="Drill">
          <button type="button" aria-pressed={kind === 'lay'} onClick={() => setQuery('/practice', {})}>Find the box</button>
          <button type="button" aria-pressed={kind === 'flip'} onClick={() => setQuery('/practice', { drill: 'flip' })}>Mind your p’s and q’s</button>
        </div>
      </header>
      <Drill key={kind} kind={kind} best={best[kind]} onBest={(drill, score) => setBest(keepBest(drill, score))} />
    </>
  )
}
