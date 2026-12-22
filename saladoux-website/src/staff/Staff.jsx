import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import Board from './Board.jsx'
import Cafe from './Cafe.jsx'
import Counter from './Counter.jsx'
import { chime, testSound, wake, watchSound } from './device.js'

const POLL_MS = 8000
/** While an order is due and nobody has started it, the sound repeats this often. */
const REPEAT_MS = 60_000
const TABS = [['orders', 'Orders'], ['counter', 'Counter'], ['cafe', 'Café']]

function SignIn({ onDone }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const submit = async (e) => {
    e.preventDefault()
    wake() // the tap on "Sign in" is what lets this page make a sound later
    try {
      await api('/staff/session', { method: 'POST', body: { password } })
      onDone()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <main><form className="signin" onSubmit={submit}>
      <h1>Saladoux staff</h1>
      <label htmlFor="password">Password</label>
      <input id="password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} aria-describedby="signin-error" />
      <p id="signin-error" role="alert" className="bad">{error}</p>
      <button type="submit" className="act">Sign in</button>
    </form></main>
  )
}

/** The orders, kept up to date whichever tab is open, with a sound for each one that needs attention. */
function useBoard(date, onSignedOut) {
  const [board, setBoard] = useState(null)
  const [lost, setLost] = useState(false)
  const latest = useRef(0)
  const shown = useRef(false)
  const heard = useRef({ newest: Infinity, at: 0 })

  const load = useCallback(async () => {
    const request = ++latest.current
    const query = new URLSearchParams(date ? { date } : {})
    // Tells the server that the kitchen can see its orders. Without this it emails the café about them instead.
    if (shown.current && document.visibilityState === 'visible') query.set('showing', '1')
    try {
      const next = await api(`/staff/board?${query}`)
      if (request !== latest.current) return
      setLost(false)
      setBoard(next)
    } catch (error) {
      if (error.status === 401) onSignedOut()
      else setLost(true)
    }
  }, [date, onSignedOut])

  useEffect(() => {
    load()
    const timer = setInterval(load, POLL_MS)
    document.addEventListener('visibilitychange', load)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', load)
    }
  }, [load])

  useEffect(() => {
    if (!board) return
    shown.current = true
    const { newest, due, unstarted } = board.alerts
    if (newest > heard.current.newest || (due > 0 && Date.now() - heard.current.at >= REPEAT_MS)) {
      chime()
      heard.current.at = Date.now()
    }
    heard.current.newest = newest
    document.title = unstarted ? `(${unstarted}) Orders · Saladoux staff` : 'Orders · Saladoux staff'
  }, [board])

  return { board, lost, load }
}

function SignedIn({ onSignedOut }) {
  const [tab, setTab] = useState('orders')
  const [date, setDate] = useState('')
  const [problem, setProblem] = useState('')
  const [sound, setSound] = useState(true)
  const { board, lost, load } = useBoard(date, onSignedOut)

  useEffect(() => {
    const events = ['click', 'keydown', 'visibilitychange']
    events.forEach((e) => document.addEventListener(e, wake))
    wake()
    const stop = watchSound(setSound)
    return () => {
      events.forEach((e) => document.removeEventListener(e, wake))
      stop()
    }
  }, [])

  /** Anything staff do goes through here. Returns null when it did not work, after saying why. */
  const call = useCallback(async (path, { onFields, ...options } = {}) => {
    setProblem('')
    try {
      return await api(`/staff${path}`, options)
    } catch (error) {
      if (error.status === 401) onSignedOut()
      else {
        setProblem(error.message)
        if (error.fields) onFields?.(error.fields)
      }
      return null
    }
  }, [onSignedOut])

  const unstarted = board?.alerts.unstarted ?? 0
  return (
    <>
      <header className="top">
        <div className="bar">
          <h1>Saladoux</h1>
          <nav aria-label="Staff">
            {TABS.map(([id, label]) => (
              <button key={id} type="button" aria-current={tab === id ? 'page' : undefined} onClick={() => { setTab(id); setProblem(''); load() }}>
                {label}{id === 'orders' && unstarted ? <> <span className="bar__count">{unstarted}<span className="sr-only"> to start</span></span></> : null}
              </button>
            ))}
          </nav>
          <button type="button" className="bar__out" onClick={async () => { await call('/session', { method: 'DELETE' }); onSignedOut() }}>Sign out</button>
        </div>
        <div role="alert">
          {lost ? <p className="strip strip--bad">Can’t reach the website, so new orders won’t show. Check the wi-fi. It will catch up by itself.</p> : null}
          {problem ? <p className="strip strip--bad">{problem} <button type="button" className="act act--quiet" onClick={() => setProblem('')}>OK</button></p> : null}
        </div>
        {sound ? null : <p className="strip">Sound is off, so you won’t hear new orders. <button type="button" className="act" onClick={testSound}>Turn it on</button></p>}
        {board?.alerts.emailsStuck ? <p className="strip">Order emails aren’t reaching customers. You can carry on, but tell whoever looks after the website.</p> : null}
      </header>
      <main>
        {tab === 'orders' ? <Board board={board} load={load} call={call} onDate={setDate} /> : null}
        {tab === 'counter' ? <Counter call={call} /> : null}
        {tab === 'cafe' ? <Cafe call={call} onTab={setTab} /> : null}
      </main>
    </>
  )
}

export default function Staff() {
  const [state, setState] = useState('checking')
  useEffect(() => {
    api('/staff/board').then(() => setState('in'), (error) => setState(error.status === 401 ? 'out' : 'lost'))
  }, [])
  // A fresh start each time, so a screen that is left on for weeks still picks up new versions of the site.
  const signedOut = useCallback(() => window.location.reload(), [])

  if (state === 'checking') return null
  if (state === 'lost') return <main className="signin"><h1>Saladoux staff</h1><p>Can’t reach the website. Check the wi-fi.</p><button type="button" className="act" onClick={() => window.location.reload()}>Try again</button></main>
  if (state === 'out') return <SignIn onDone={() => setState('in')} />
  return <SignedIn onSignedOut={signedOut} />
}
