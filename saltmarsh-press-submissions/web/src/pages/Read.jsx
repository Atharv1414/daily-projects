import { useEffect, useRef, useState } from 'react'
import { fieldErrors, request, useResource } from '../api.js'
import Rubric from '../components/Rubric.jsx'
import { clockTime, thousands } from '../lib/format.js'
import { saveToken, savedToken } from '../session.js'
import SignIn from './SignIn.jsx'

const NEXT = {
  reading: 'It needs one more read before it goes to an editor.',
  tiebreak: 'You and the first reader were far apart, so a third reader will decide.',
  editor: 'Both reads are in: it goes to the editor’s desk.',
}

function Manuscript({ m, token, onDone }) {
  const [scores, setScores] = useState({})
  const [note, setNote] = useState('')
  const [errors, setErrors] = useState({})
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const paragraphs = m.opening.split(/\n{2,}|(?<=\.)\s{2,}/)

  async function send(event) {
    event.preventDefault()
    const missing = m.rubric.filter((c) => !scores[c.key])
    if (missing.length) {
      setErrors(Object.fromEntries(missing.map((c) => [c.key, 'Choose a score.'])))
      document.querySelector(`input[name="score-${missing[0].key}"]`)?.focus()
      return
    }
    setBusy(true)
    setProblem('')
    try {
      const result = await request(`/queue/${m.ref}/read`, { method: 'POST', token, body: { scores, note } })
      onDone(result)
    } catch (e) {
      setErrors(fieldErrors(e))
      setProblem(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function release() {
    await request(`/queue/${m.ref}/release`, { method: 'POST', token })
    onDone(null)
  }

  return (
    <div className="reading">
      <article className="manuscript" aria-labelledby="ms-title">
        <p className="eyebrow">
          {m.ref} · {m.genre} · {thousands(m.words)} words {m.tiebreak && <span className="tag">third read</span>}
        </p>
        <h2 id="ms-title" className="manuscript__title">
          {m.title}
        </h2>
        <p className="manuscript__pitch">{m.pitch}</p>
        <div className="manuscript__pages">
          {paragraphs.map((p, i) => (
            <p key={i}>{p}</p>
          ))}
        </div>
      </article>
      <form className="scorecard" onSubmit={send} aria-labelledby="score-title">
        <h2 id="score-title" className="scorecard__title">
          Your read
        </h2>
        <p className="scorecard__lease">Held for you until {clockTime(m.lease_until)}. You won&rsquo;t see the other scores until yours are in.</p>
        <Rubric rubric={m.rubric} scores={scores} onChange={setScores} errors={errors} />
        <div className="field">
          <label className="field__label" htmlFor="note">
            Note for the editor <span className="field__optional">(optional)</span>
          </label>
          <textarea id="note" rows={3} value={note} onChange={(e) => setNote(e.target.value)} maxLength={800} />
        </div>
        {problem && (
          <p className="notice notice--error" role="alert">
            {problem}
          </p>
        )}
        <div className="form__actions">
          <button type="button" className="button button--quiet" onClick={release}>
            Put it back
          </button>
          <button className="button button--primary" type="submit" disabled={busy}>
            {busy ? 'Saving…' : 'Send my scores'}
          </button>
        </div>
      </form>
    </div>
  )
}

export default function Read() {
  const [token, setToken] = useState(savedToken)
  const [me, setMe] = useState(null)
  const [manuscript, setManuscript] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const queue = useResource(token ? '/queue' : null, token)
  const heading = useRef(null)

  useEffect(() => {
    if (token && !me) request('/me', { token }).then(setMe, () => setToken(''))
  }, [token, me])
  useEffect(() => {
    if (queue.data?.current && !manuscript) setManuscript(queue.data.current)
  }, [queue.data, manuscript])

  if (!token) {
    return (
      <SignIn
        title="The reading desk"
        lede="Readers claim the next manuscript, read it blind, and score it. Your token is kept for this tab only."
        demo="SALT-READ-TERN-4471"
        onSignedIn={(t, who) => {
          setToken(t)
          setMe(who)
        }}
      />
    )
  }

  async function claim() {
    setError('')
    setResult(null)
    try {
      const { manuscript: m } = await request('/queue/claim', { method: 'POST', token })
      if (!m) setError('Nothing is waiting for you. Thank you!')
      setManuscript(m)
      setTimeout(() => heading.current?.focus(), 0)
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <section className="page page--wide">
      <header className="page__head page__head--row">
        <div>
          <p className="eyebrow">Signed in as {me?.name ?? '…'}</p>
          <h1 tabIndex={-1} ref={heading}>
            The reading desk
          </h1>
        </div>
        <button
          type="button"
          className="button button--quiet"
          onClick={() => {
            saveToken('')
            setToken('')
            setMe(null)
            setManuscript(null)
          }}
        >
          Sign out
        </button>
      </header>
      {queue.data && (
        <dl className="tally">
          <div>
            <dt>Waiting for you</dt>
            <dd>{queue.data.for_you}</dd>
          </div>
          <div>
            <dt>Third reads</dt>
            <dd>{queue.data.tiebreaks}</dd>
          </div>
          <div>
            <dt>You have read</dt>
            <dd>{queue.data.read_by_you}</dd>
          </div>
        </dl>
      )}
      {result && (
        <div className="notice notice--ok" role="status">
          Thank you: your scores for {result.ref} are in. {NEXT[result.status]}
        </div>
      )}
      {error && <p className="notice">{error}</p>}
      {manuscript ? (
        <Manuscript
          m={manuscript}
          token={token}
          onDone={(r) => {
            setManuscript(null)
            setResult(r)
            queue.reload()
          }}
        />
      ) : (
        <button type="button" className="button button--primary button--large" onClick={claim}>
          Claim the next manuscript
        </button>
      )}
    </section>
  )
}
