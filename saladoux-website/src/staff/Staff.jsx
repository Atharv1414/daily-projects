import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import Board from './Board.jsx'
import Counter from './Counter.jsx'

function SignIn({ onDone }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const submit = async (e) => {
    e.preventDefault()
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

export default function Staff() {
  const [state, setState] = useState('checking')
  const [tab, setTab] = useState('orders')
  const [problem, setProblem] = useState('')

  /** Every staff request goes through here, so a session that has ended always leads back to sign-in. */
  const call = useCallback(async (path, options) => {
    try {
      const result = await api(`/staff${path}`, options)
      setProblem('')
      return result
    } catch (error) {
      if (error.status === 401) setState('out')
      else setProblem(error.message)
      return null
    }
  }, [])

  const enter = useCallback(async () => {
    if (await call('/board')) setState('in')
    else setState((s) => (s === 'checking' ? 'out' : s))
  }, [call])
  useEffect(() => { enter() }, [enter])

  if (state === 'checking') return null
  if (state === 'out') return <SignIn onDone={enter} />
  return (
    <>
      <header className="bar">
        <h1>Saladoux</h1>
        <nav aria-label="Staff">
          {[['orders', 'Orders'], ['counter', 'Counter']].map(([id, label]) => <button key={id} type="button" aria-current={tab === id ? 'page' : undefined} onClick={() => setTab(id)}>{label}</button>)}
        </nav>
        <button type="button" className="bar__out" onClick={async () => { await call('/session', { method: 'DELETE' }); setState('out') }}>Sign out</button>
      </header>
      <div role="alert">{problem ? <p className="problem">{problem}</p> : null}</div>
      <main>{tab === 'orders' ? <Board call={call} /> : <Counter call={call} />}</main>
    </>
  )
}
