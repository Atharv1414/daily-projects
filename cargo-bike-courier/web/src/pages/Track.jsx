import { useEffect, useState } from 'react'
import CityMap from '../components/CityMap.jsx'
import Timeline from '../components/Timeline.jsx'
import { api } from '../lib/api.js'
import { normaliseCode } from '../lib/codes.js'
import { dayLabel, km, pounds, STATUS_LABEL, timeLabel } from '../lib/format.js'
import { SIZES } from '../lib/pricing.js'
import { Link, useRouter } from '../lib/router.jsx'

function CodeForm({ initial = '' }) {
  const { navigate } = useRouter()
  const [text, setText] = useState(initial)
  const [error, setError] = useState(null)
  return (
    <form
      className="code-form"
      noValidate
      onSubmit={(e) => {
        e.preventDefault()
        const code = normaliseCode(text)
        if (!code) {
          setError('That is not a Steepside code. Codes look like SS-7HQ2M8; check for a typo.')
          return
        }
        setError(null)
        navigate(`/track/${code}`)
      }}
    >
      <label className={`field${error ? ' has-error' : ''}`}>
        <span>Tracking code</span>
        {error && (
          <span className="field__error" id="code-error">
            {error}
          </span>
        )}
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="SS-"
          autoCapitalize="characters"
          spellCheck={false}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? 'code-error' : undefined}
        />
      </label>
      <button type="submit" className="button button--primary">
        Track
      </button>
    </form>
  )
}

export default function Track({ code }) {
  const { search } = useRouter()
  const isNew = new URLSearchParams(search).has('new')
  const [state, setState] = useState({ status: code ? 'loading' : 'idle' })
  const [cancelState, setCancelState] = useState(null)

  useEffect(() => {
    if (!code) return undefined
    let live = true
    setState({ status: 'loading' })
    api(`/jobs/${encodeURIComponent(code)}`)
      .then((job) => live && setState({ status: 'ready', job }))
      .catch((error) => live && setState({ status: error.status === 404 ? 'missing' : 'error', message: error.message }))
    return () => {
      live = false
    }
  }, [code])

  const cancel = async () => {
    setCancelState('working')
    try {
      const job = await api(`/jobs/${state.job.code}/cancel`, { method: 'POST' })
      setState({ status: 'ready', job })
      setCancelState(null)
    } catch (error) {
      setCancelState(error.message)
    }
  }

  const job = state.job
  return (
    <div className="track">
      <header className="page-head">
        <p className="eyebrow">Track a parcel</p>
        <h1 tabIndex={-1}>{job ? `${STATUS_LABEL[job.status]}: ${job.code}` : 'Where is my parcel?'}</h1>
        {!code && <p>Enter the code from your booking confirmation. Lower case and spaces are fine.</p>}
      </header>

      {!job && <CodeForm initial={code ?? ''} />}
      {state.status === 'loading' && <p className="muted">Looking it up…</p>}
      {state.status === 'missing' && (
        <p className="inline-error" role="alert">
          {state.message} If you booked by phone, the code is in your text message.
        </p>
      )}
      {state.status === 'error' && (
        <p className="inline-error" role="alert">
          {state.message}
        </p>
      )}

      {job && (
        <div className="track__grid">
          <section className="panel track__status" aria-labelledby="progress-title">
            {isNew && job.status === 'booked' && (
              <div className="notice" role="status">
                <strong>Booked.</strong> Keep this code: <span className="mono">{job.code}</span>. You can cancel free of
                charge until a rider takes the job.
              </div>
            )}
            <h2 id="progress-title">Progress</h2>
            <Timeline status={job.status} events={job.events} />
            <dl className="facts">
              <div>
                <dt>From</dt>
                <dd>{job.pickup.name}</dd>
              </div>
              <div>
                <dt>To</dt>
                <dd>
                  {job.dropoff.name}, for {job.recipient}
                </dd>
              </div>
              <div>
                <dt>Collection</dt>
                <dd>
                  {dayLabel(job.slot.starts_at)}, {timeLabel(job.slot.starts_at)} to {timeLabel(job.slot.ends_at)}
                </dd>
              </div>
              <div>
                <dt>Load</dt>
                <dd>
                  {SIZES[job.size].label}, {job.kg} kg
                </dd>
              </div>
              <div>
                <dt>Rider</dt>
                <dd>{job.rider ?? 'Not assigned yet'}</dd>
              </div>
              <div>
                <dt>Route</dt>
                <dd>
                  {km(job.route.distance_m)}, {job.route.climb_m} m up
                </dd>
              </div>
              <div>
                <dt>Price</dt>
                <dd>{pounds(job.price.total_pence)} including VAT</dd>
              </div>
            </dl>
            {job.status === 'booked' && (
              <div className="track__actions">
                <button type="button" className="button button--quiet" onClick={cancel} disabled={cancelState === 'working'}>
                  Cancel this delivery
                </button>
                {cancelState && cancelState !== 'working' && (
                  <p className="inline-error" role="alert">
                    {cancelState}
                  </p>
                )}
              </div>
            )}
            <p>
              <Link to="/track">Track another parcel</Link>
            </p>
          </section>
          <div className="track__map">
            <CityMap
              route={job.route}
              pickup={job.pickup.id}
              dropoff={job.dropoff.id}
              compact
              title={`Map of the route from ${job.pickup.name} to ${job.dropoff.name}`}
            />
          </div>
        </div>
      )}
    </div>
  )
}
