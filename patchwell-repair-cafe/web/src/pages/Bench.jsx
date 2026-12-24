import { useEffect, useRef, useState } from 'react'
import { call, useApi } from '../api.js'
import Status from '../components/Status.jsx'
import { recall, remember } from '../lib/store.js'
import { OUTCOMES, SKILLS, clock, longDate, plural } from '../lib/words.js'

const WORD = { open: 'Free', booked: 'Waiting', mending: 'On the bench', done: 'Done' }

function SignIn({ refused, onCode }) {
  const [code, setCode] = useState('')
  return (
    <div className="page page--narrow">
      <h1>On the bench</h1>
      <p className="lede">For volunteers. The code is on the inside of the tool cupboard door.</p>
      <form onSubmit={(event) => { event.preventDefault(); if (code.trim()) onCode(code.trim()) }}>
        <div className="field">
          <label htmlFor="bench-code">Bench code</label>
          {refused && <p className="field__error" id="bench-error" role="alert">{refused}</p>}
          <input
            id="bench-code"
            value={code}
            autoComplete="off"
            aria-invalid={Boolean(refused)}
            aria-describedby={refused ? 'bench-error' : undefined}
            onChange={(e) => setCode(e.target.value)}
          />
        </div>
        <button className="button" type="submit">Open the board</button>
      </form>
    </div>
  )
}

function Finish({ slot, onDone, onClose, send }) {
  const [outcome, setOutcome] = useState('')
  const [note, setNote] = useState('')
  const [error, setError] = useState(null)
  const box = useRef(null)

  useEffect(() => box.current?.focus(), [])

  const submit = async (event) => {
    event.preventDefault()
    if (!outcome) return setError('Choose how it went')
    if (note.trim().length < 8) return setError('Write a line for the next person who brings one of these')
    try {
      await send(`/bench/${slot.id}/finish`, { outcome, note: note.trim() })
      return onDone(`${slot.job.name}'s job is in the ledger`)
    } catch (problem) {
      return setError(problem.message)
    }
  }

  return (
    <form className="finish" onSubmit={submit} aria-label={`Finish ${slot.job.name}'s job`}>
      <fieldset className="chips">
        <legend tabIndex="-1" ref={box}>How did it go?</legend>
        {Object.entries(OUTCOMES).map(([id, o]) => (
          <label key={id}>
            <input type="radio" name={`outcome-${slot.id}`} checked={outcome === id} onChange={() => setOutcome(id)} />
            <span>{o.label}</span>
          </label>
        ))}
      </fieldset>
      <div className="field">
        <label htmlFor={`note-${slot.id}`}>What was it, and what did you do?</label>
        <textarea id={`note-${slot.id}`} rows="2" maxLength={280} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      {error && <p className="field__error" role="alert">{error}</p>}
      <p className="finish__actions">
        <button className="button" type="submit">Put it in the ledger</button>
        <button className="link" type="button" onClick={onClose}>Not yet</button>
      </p>
    </form>
  )
}

export default function Bench() {
  const [code, setCode] = useState(() => recall('bench'))
  const home = useApi('/home')
  const items = useApi('/items')
  const today = home.data?.sessions[0]?.date
  const headers = { authorization: `Bearer ${code}` }
  const board = useApi(code && today ? `/bench?session=${today}` : null, headers)
  const [finishing, setFinishing] = useState(null)
  const [said, setSaid] = useState('')
  const [error, setError] = useState(null)

  const refused = board.error?.status === 401 ? board.error.message : null
  if (!code || refused) {
    return <SignIn refused={refused} onCode={(next) => { remember('bench', next); setCode(next) }} />
  }
  if (!board.data || !items.data) {
    const failed = board.error ?? home.error ?? items.error
    return <div className="page"><h1>On the bench</h1><Status error={failed} onRetry={() => { home.reload(); items.reload(); board.reload() }} /></div>
  }

  const send = (path, body) => call(path, { method: 'POST', body, headers })
  const done = (message) => {
    setFinishing(null)
    setError(null)
    setSaid(message)
    board.reload()
  }
  const start = async (slot) => {
    try {
      await send(`/bench/${slot.id}/start`)
      done(`${slot.job.name}'s job has started`)
    } catch (problem) {
      setError(problem)
      board.reload()
    }
  }
  const describe = (job) => {
    const item = items.data.items.find((i) => i.id === job.item)
    return `${item.name}, ${item.parts.find((p) => p.id === job.part).name.toLowerCase()}`
  }
  const slots = board.data.people.flatMap((p) => p.slots)
  const count = (status) => slots.filter((s) => s.status === status).length

  return (
    <div className="page bench">
      <div className="bench__head">
        <h1>On the bench</h1>
        <p className="lede">
          {longDate(board.data.session)}. {plural(count('booked'), 'job')} waiting, {count('mending')} on the bench, {count('done')} done.
        </p>
        <button type="button" className="link" onClick={() => { remember('bench', null); setCode(null) }}>Close the board</button>
      </div>
      <p className="visually-hidden" role="status">{said}</p>
      {error && <Status error={error} />}
      {!board.data.today && <p className="problem">The next session isn&rsquo;t until {longDate(board.data.session)}, so nothing can be started yet.</p>}
      <div className="board">
        {board.data.people.map((person) => (
          <section key={person.repairer} aria-label={person.repairer}>
            <h2>{person.repairer}<small>{person.skills.map((s) => SKILLS[s]).join(', ')}</small></h2>
            <ol>
              {person.slots.map((slot) => (
                <li key={slot.id} className={`slot slot--${slot.status}`}>
                  <p className="slot__time">{clock(slot.start)}<span>{slot.outcome ? OUTCOMES[slot.outcome].label : WORD[slot.status]}</span></p>
                  {slot.job && (
                    <>
                      <p className="slot__job"><strong>{slot.job.name}</strong> {describe(slot.job)}</p>
                      {slot.job.note && <p className="slot__note">&ldquo;{slot.job.note}&rdquo;</p>}
                    </>
                  )}
                  {board.data.today && slot.status === 'booked' && (
                    <button type="button" className="button button--small" onClick={() => start(slot)}
                      aria-label={`Start ${slot.job.name}’s job at ${clock(slot.start)}`}>
                      Start
                    </button>
                  )}
                  {board.data.today && slot.status === 'mending' && finishing !== slot.id && (
                    <button type="button" className="button button--small" onClick={() => setFinishing(slot.id)}
                      aria-label={`Finish ${slot.job.name}’s job at ${clock(slot.start)}`}>
                      Finish
                    </button>
                  )}
                  {finishing === slot.id && slot.status === 'mending' && (
                    <Finish slot={slot} send={send} onDone={done} onClose={() => setFinishing(null)} />
                  )}
                </li>
              ))}
            </ol>
          </section>
        ))}
      </div>
    </div>
  )
}
