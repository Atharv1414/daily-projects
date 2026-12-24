import { useEffect, useRef, useState } from 'react'
import { call, useApi } from '../api.js'
import Status from '../components/Status.jsx'
import { remember } from '../lib/store.js'
import { clock, longDate, plural } from '../lib/words.js'
import { Link, navigate, setSearchParam, useSearchParam } from '../router.jsx'

const NOTE_LIMIT = 280

function Form({ item, part, sessions }) {
  const asked = useSearchParam('session')
  const session = sessions.find((s) => s.date === asked) ?? sessions.find((s) => s.free[item.skill] > 0) ?? sessions[0]
  const start = useSearchParam('start') ?? ''
  const times = useApi(`/times?session=${session.date}&item=${item.id}`)
  const [name, setName] = useState('')
  const [note, setNote] = useState('')
  const [problem, setProblem] = useState(null)
  const [sending, setSending] = useState(false)
  const nameBox = useRef(null)
  const problemBox = useRef(null)
  // One key per set of answers. If the reply is lost, sending again can't book two benches.
  const attempt = useRef({ answers: null, key: null })

  useEffect(() => {
    if (problem?.field === 'name') nameBox.current?.focus()
    else if (problem) problemBox.current?.focus()
  }, [problem])

  const submit = async (event) => {
    event.preventDefault()
    if (sending) return
    if (!name.trim()) {
      setProblem({ field: 'name', message: 'Tell us what to call you when your bench is ready' })
      return
    }
    const body = { session: session.date, item: item.id, part: part.id, start: start || null, name: name.trim(), note: note.trim() }
    const answers = JSON.stringify(body)
    if (attempt.current.answers !== answers) attempt.current = { answers, key: crypto.randomUUID() }
    setSending(true)
    setProblem(null)
    try {
      const ticket = await call('/bookings', { method: 'POST', body, headers: { 'idempotency-key': attempt.current.key } })
      remember('ticket', { ref: ticket.ref, code: ticket.token, fresh: true })
      navigate('/ticket')
    } catch (error) {
      setSending(false)
      setProblem({ field: error.details[0]?.field, message: error.message, code: error.code, others: error.code === 'slot_taken' ? error.details : [] })
      if (error.code === 'slot_taken') times.reload()
    }
  }

  const nameProblem = problem?.field === 'name' ? problem.message : null

  return (
    <form className="book" onSubmit={submit} noValidate>
      <section className="book__what" aria-label="What you're bringing">
        <p>
          You&rsquo;re bringing <strong>{item.a_name}</strong>, and it sounds like the <strong>{part.name.toLowerCase()}</strong>.{' '}
          <Link to={`/mend?item=${item.id}&part=${part.id}`}>Change this</Link>
        </p>
        {part.bring !== 'Nothing extra' && <p>Remember: {part.bring[0].toLowerCase() + part.bring.slice(1)}.</p>}
      </section>

      {problem && !nameProblem && (
        <div className="problem" role="alert" tabIndex="-1" ref={problemBox}>
          <p><strong>{problem.message}</strong></p>
          {problem.others?.length > 0 && (
            <p className="problem__others">
              {problem.others.map((t) => (
                <button
                  key={t.start}
                  type="button"
                  className="button button--quiet"
                  onClick={() => { setSearchParam('start', t.start); setProblem(null) }}
                >
                  {clock(t.start)}
                </button>
              ))}
            </p>
          )}
        </div>
      )}

      <fieldset className="days">
        <legend>Which Saturday?</legend>
        {sessions.map((s) => {
          const free = s.free[item.skill] ?? 0
          return (
            <label key={s.date} className={free ? '' : 'is-full'}>
              <input
                type="radio"
                name="session"
                checked={s.date === session.date}
                disabled={!free}
                onChange={() => navigate(`/book?item=${item.id}&part=${part.id}&session=${s.date}`, { replace: true })}
              />
              <span>{longDate(s.date)}<small>{free ? `${plural(free, 'bench', 'benches')} free` : 'Full'}</small></span>
            </label>
          )
        })}
      </fieldset>

      <fieldset className="times">
        <legend>What time?</legend>
        {times.error && <Status error={times.error} onRetry={times.reload} />}
        {!times.error && !times.data && <Status>Checking the benches…</Status>}
        {times.data && (
          <>
            <label className="times__any">
              <input type="radio" name="start" checked={!start} onChange={() => setSearchParam('start', null)} />
              <span>I don&rsquo;t mind</span>
            </label>
            {times.data.times.map((t) => (
              <label key={t.start}>
                <input
                  type="radio"
                  name="start"
                  checked={start === t.start}
                  disabled={!t.free}
                  onChange={() => setSearchParam('start', t.start)}
                />
                <span>{clock(t.start)}{!t.free && <small>Full</small>}</span>
              </label>
            ))}
          </>
        )}
      </fieldset>

      <div className="field">
        <label htmlFor="name">Your first name</label>
        {nameProblem && <p className="field__error" id="name-error">{nameProblem}</p>}
        <input
          id="name"
          ref={nameBox}
          value={name}
          maxLength={40}
          autoComplete="given-name"
          aria-invalid={Boolean(nameProblem)}
          aria-describedby={nameProblem ? 'name-error' : undefined}
          onChange={(event) => setName(event.target.value)}
        />
      </div>

      <div className="field">
        <label htmlFor="note">Anything we should know? <span>(optional)</span></label>
        <p className="field__hint" id="note-hint">What it does, what you&rsquo;ve tried, why it matters to you.</p>
        <textarea
          id="note"
          rows="3"
          value={note}
          maxLength={NOTE_LIMIT}
          aria-describedby="note-hint"
          onChange={(event) => setNote(event.target.value)}
        />
        {note.length > NOTE_LIMIT - 60 && <p className="field__hint" role="status">{plural(NOTE_LIMIT - note.length, 'letter')} left</p>}
      </div>

      <button className="button" type="submit" aria-disabled={sending}>{sending ? 'Booking…' : 'Book this bench'}</button>
      <p className="book__small">We don&rsquo;t ask for an email or a phone number. You&rsquo;ll get a ticket with a code to keep.</p>
    </form>
  )
}

export default function Book() {
  const list = useApi('/items')
  const home = useApi('/home')
  const itemId = useSearchParam('item')
  const partId = useSearchParam('part')
  const item = list.data?.items.find((i) => i.id === itemId)
  const part = item?.parts.find((p) => p.id === partId)
  const ready = list.data && home.data

  return (
    <div className="page page--narrow">
      <h1>Book a bench</h1>
      {!ready && <Status error={list.error ?? home.error} onRetry={() => { list.reload(); home.reload() }} />}
      {ready && part && <Form item={item} part={part} sessions={home.data.sessions} />}
      {ready && !part && (
        <>
          <p className="lede">First tell us what&rsquo;s broken, so we can find you the right person.</p>
          <p><Link className="button" to="/mend">Show us what&rsquo;s broken</Link></p>
        </>
      )}
    </div>
  )
}
