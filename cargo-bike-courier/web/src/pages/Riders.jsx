import { useCallback, useEffect, useState } from 'react'
import { api, riderSession, saveRiderSession } from '../lib/api.js'
import { km, pounds } from '../lib/format.js'
import { SIZES } from '../lib/pricing.js'

function Login({ onSignedIn }) {
  const [riders, setRiders] = useState({ status: 'loading', list: [] })
  const [riderId, setRiderId] = useState('')
  const [pin, setPin] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api('/riders')
      .then((list) => setRiders({ status: 'ready', list }))
      .catch((e) => setRiders({ status: 'error', list: [], message: e.message }))
  }, [])

  const submit = async (event) => {
    event.preventDefault()
    if (!riderId) return setError('Choose your name.')
    if (!/^\d{4}$/.test(pin)) return setError('Your PIN is four digits.')
    setBusy(true)
    setError(null)
    try {
      const session = await api('/riders/login', { method: 'POST', body: { rider_id: Number(riderId), pin } })
      saveRiderSession(session)
      onSignedIn(session)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  if (riders.status === 'error') {
    return (
      <p className="inline-error" role="alert">
        {riders.message}
      </p>
    )
  }
  return (
    <form className="panel login" onSubmit={submit} noValidate>
      <h2>Sign in to the board</h2>
      {error && (
        <p className="inline-error" role="alert" id="login-error">
          {error}
        </p>
      )}
      <label className="field">
        <span>Rider</span>
        <select value={riderId} onChange={(e) => setRiderId(e.target.value)} aria-describedby={error ? 'login-error' : undefined}>
          <option value="">Choose your name</option>
          {riders.list.map((r) => (
            <option key={r.id} value={r.id}>
              {r.name} ({r.bike === 'trike' ? 'trike' : 'two-wheeler'})
            </option>
          ))}
        </select>
      </label>
      <label className="field field--narrow">
        <span>PIN</span>
        <input value={pin} onChange={(e) => setPin(e.target.value)} inputMode="numeric" autoComplete="off" maxLength={4} type="password" />
      </label>
      <p className="muted">Demo: every rider&rsquo;s PIN is 2468. Five wrong PINs lock a rider out for ten minutes.</p>
      <button type="submit" className="button button--primary" disabled={busy}>
        {busy ? 'Signing in…' : 'Sign in'}
      </button>
    </form>
  )
}

function JobRow({ job, children }) {
  return (
    <li className="job">
      <div className="job__main">
        <span className="job__route">
          {job.pickup} <span aria-hidden="true">→</span> {job.dropoff}
        </span>
        <span className="job__meta">
          {job.slot} · {SIZES[job.size].label}, {job.kg} kg · {km(job.distance_m)}, {job.climb_m} m up
          {job.speed !== 'scheduled' && <span className={`tag tag--${job.speed}`}>{job.speed === 'express' ? 'Express' : 'Same day'}</span>}
        </span>
      </div>
      <span className="job__pay">{pounds(job.rider_pay_pence)}</span>
      <div className="job__actions">{children}</div>
    </li>
  )
}

function Board({ session, onSignOut }) {
  const [board, setBoard] = useState(null)
  const [message, setMessage] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      setBoard(await api('/board', { auth: true }))
    } catch (e) {
      if (e.status === 401) onSignOut()
      else setMessage({ kind: 'error', text: e.message })
    }
  }, [onSignOut])

  useEffect(() => {
    load()
  }, [load])

  const act = async (path, body, success) => {
    setBusy(true)
    setMessage(null)
    try {
      const job = await api(path, { method: 'POST', body, auth: true })
      setMessage({ kind: 'ok', text: success(job) })
      await load()
    } catch (e) {
      setMessage({ kind: 'error', text: e.message })
      await load()
    } finally {
      setBusy(false)
    }
  }

  if (!board) return <p className="muted">Loading the board…</p>
  const full = board.mine.length >= board.rider.max_active
  return (
    <div className="board">
      <div className="board__head panel">
        <div>
          <h2>Morning, {session.rider.name.split(' ')[0]}</h2>
          <p className="muted">
            {board.rider.bike === 'trike' ? 'Cargo trike' : 'Two-wheeler'} · {board.today.deliveries} delivered today ·{' '}
            {pounds(board.today.pay_pence)} earned
          </p>
        </div>
        <div className="board__buttons">
          <button
            type="button"
            className="button button--primary"
            disabled={busy || full}
            onClick={() => act('/board/claim-next', undefined, (j) => `You have ${j.pickup} to ${j.dropoff}. Code ${j.code}.`)}
          >
            Take the next job
          </button>
          <button type="button" className="button button--quiet" onClick={onSignOut}>
            Sign out
          </button>
        </div>
      </div>
      <p className={`board__message board__message--${message?.kind ?? 'none'}`} role="status" aria-live="polite">
        {message?.text ?? (full ? `You have ${board.rider.max_active} jobs in hand: deliver one before taking more.` : '')}
      </p>

      <section aria-labelledby="mine-title">
        <h2 id="mine-title">In your bag ({board.mine.length})</h2>
        {board.mine.length === 0 ? (
          <p className="empty">Nothing yet. Take the next job, or pick one below.</p>
        ) : (
          <ul className="jobs">
            {board.mine.map((job) => (
              <JobRow key={job.code} job={job}>
                {job.status === 'claimed' ? (
                  <>
                    <button type="button" className="button button--small" disabled={busy} onClick={() => act(`/jobs/${job.code}/advance`, { to: 'picked_up' }, () => `Collected ${job.code}.`)}>
                      Collected
                    </button>
                    <button type="button" className="button button--small button--quiet" disabled={busy} onClick={() => act(`/jobs/${job.code}/advance`, { to: 'booked' }, () => `Handed ${job.code} back to the board.`)}>
                      Hand back
                    </button>
                  </>
                ) : (
                  <button type="button" className="button button--small" disabled={busy} onClick={() => act(`/jobs/${job.code}/advance`, { to: 'delivered' }, () => `Delivered ${job.code}. Nice one.`)}>
                    Delivered
                  </button>
                )}
              </JobRow>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="open-title">
        <h2 id="open-title">Open jobs you can carry ({board.open.length})</h2>
        {board.open.length === 0 ? (
          <p className="empty">The board is clear. Time for a brew.</p>
        ) : (
          <ul className="jobs">
            {board.open.map((job) => (
              <JobRow key={job.code} job={job}>
                <button type="button" className="button button--small" disabled={busy || full} onClick={() => act(`/jobs/${job.code}/claim`, undefined, () => `${job.code} is yours.`)}>
                  Take
                </button>
              </JobRow>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}

export default function Riders() {
  const [session, setSession] = useState(riderSession)
  const signOut = useCallback(() => {
    saveRiderSession(null)
    setSession(null)
  }, [])
  return (
    <div className="riders">
      <header className="page-head">
        <p className="eyebrow">For riders</p>
        <h1 tabIndex={-1}>The board</h1>
        <p>
          Jobs are offered earliest slot first and express first within a slot. Two riders can never take the same job,
          and nobody carries more than three at once.
        </p>
      </header>
      {session ? <Board session={session} onSignOut={signOut} /> : <Login onSignedIn={setSession} />}
    </div>
  )
}
