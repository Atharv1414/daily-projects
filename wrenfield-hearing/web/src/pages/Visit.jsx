import { useEffect, useState } from 'react'
import SlotPicker from '../components/SlotPicker.jsx'
import { api, codes } from '../lib/api.js'
import { addDays, clock, longDate, serviceOf, staffOf } from '../lib/diary.js'
import { Link, navigate } from '../router.jsx'

const BRING = {
  check: 'Bring your glasses and a list of any medicines. Try to avoid loud places the day before.',
  wax: 'Put a few drops of olive oil in each ear for three nights beforehand.',
  fitting: 'Bring someone whose voice matters to you. We tune to real voices.',
  review: 'Bring your aids, and notes on what has annoyed you.',
  tinnitus: 'Nothing to bring. Come as you are.',
}

function Finder({ reference = '', onFound }) {
  const [ref, setRef] = useState(reference)
  const [code, setCode] = useState('')
  const [error, setError] = useState(null)
  const submit = async (event) => {
    event.preventDefault()
    const clean = [ref.trim().toUpperCase(), code.trim().toUpperCase()]
    if (!/^[A-Z0-9]{8}$/.test(clean[0]) || !clean[1]) {
      setError('Enter the reference, which starts with WH and has eight characters, and the code.')
      return
    }
    try {
      onFound(await api.get(...clean))
    } catch (e) {
      setError(e.message)
    }
  }
  return (
    <form onSubmit={submit} noValidate className="details">
      <header className="page-head"><h1>Your visit</h1><p>Your confirmation has a reference and a private code. Enter both to see, move or cancel your visit.</p></header>
      {error && <p className="problem" role="alert">{error}</p>}
      <div className="field"><label htmlFor="reference">Reference</label><input id="reference" value={ref} autoComplete="off" onChange={(e) => setRef(e.target.value)} /></div>
      <div className="field"><label htmlFor="code">Code</label><input id="code" value={code} autoComplete="off" onChange={(e) => setCode(e.target.value)} /></div>
      <button type="submit" className="button">Find my visit</button>
    </form>
  )
}

function When({ visit }) {
  return (
    <p className="visit__when">
      <strong>{longDate(visit.day)}</strong>
      <span>{clock(visit.start)} to {clock(visit.start + visit.quarters)}, {visit.room}, with {staffOf(visit.staff_id).name}</span>
    </p>
  )
}

export default function Visit({ reference }) {
  const known = reference ? codes.get(reference) : null
  const [visit, setVisit] = useState(null)
  const [failed, setFailed] = useState(!known)
  const [mode, setMode] = useState('view')
  const [slot, setSlot] = useState(null)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState('')

  useEffect(() => {
    if (!known) return undefined
    let current = true
    api.get(reference, known).then((v) => current && setVisit(v)).catch(() => current && setFailed(true))
    return () => { current = false }
  }, [reference, known])

  const found = (v) => {
    codes.set(v.ref, v.code)
    setVisit(v)
    if (v.ref !== reference) navigate(`/visits/${v.ref}`)
  }
  if (!visit) return failed ? <Finder reference={reference} onFound={found} /> : <p className="page-head" role="status">Finding your visit</p>

  const act = async (work, done) => {
    setError(null)
    try {
      setVisit(await work())
      setMode('view')
      setSlot(null)
      setMessage(done)
    } catch (e) {
      setError(e.message)
    }
  }
  const service = serviceOf(visit.service)
  const paired = visit.service === 'review' || visit.follow_up

  if (visit.status !== 'booked') {
    return (
      <header className="page-head">
        <h1>{visit.status === 'cancelled' ? 'Cancelled' : 'Not booked yet'}</h1>
        <p role="status">{visit.status === 'cancelled' ? 'The time is free for someone else, and your details are gone from our diary.' : 'We were keeping this time but it was never confirmed.'}</p>
        <p><Link to="/book">Book another visit</Link></p>
      </header>
    )
  }
  return (
    <div className="visit">
      <header className="page-head">
        <h1>{service.name}</h1>
        <p>You’re booked, {visit.name.split(' ')[0]}. {BRING[visit.service]}</p>
      </header>
      <p role="status" className="visit__message">{message}</p>
      <div className="visit__card">
        <When visit={visit} />
        {visit.follow_up && <><h2>Then your follow-up</h2><When visit={visit.follow_up} /></>}
        <dl className="visit__codes">
          <div><dt>Reference</dt><dd>{visit.ref}</dd></div>
          <div><dt>Private code</dt><dd>{visit.code}</dd></div>
        </dl>
        <p className="note">Write both down. You’ll need them to change this visit from another device.</p>
      </div>
      {error && <p className="problem" role="alert">{error}</p>}
      {mode === 'view' && (
        <p className="actions">
          <button type="button" className="button" onClick={() => { setMode('move'); setMessage('') }}>Move it</button>
          <button type="button" className="quiet" onClick={() => { setMode('cancel'); setMessage('') }}>Cancel it</button>
        </p>
      )}
      {mode === 'cancel' && (
        <div className="visit__cancel">
          <p>Cancel {visit.follow_up ? 'both visits' : 'this visit'}? Your details are deleted at the same time.</p>
          <p className="actions">
            <button type="button" className="button" onClick={() => act(() => api.cancel(visit.ref, visit.code), '')}>Yes, cancel</button>
            <button type="button" className="quiet" onClick={() => setMode('view')}>Keep it</button>
          </p>
        </div>
      )}
      {mode === 'move' && (
        <div>
          <SlotPicker service={visit.service} staffId={paired ? visit.staff_id : null} value={slot} onChange={setSlot} label="Move it to"
            latest={visit.follow_up ? addDays(visit.follow_up.day, -14) : undefined} />
          <p className="actions">
            <button type="button" className="button" disabled={!slot} onClick={() => act(() => api.move(visit.ref, visit.code, slot), 'Moved. Your old time is free again.')}>Move my visit</button>
            <button type="button" className="quiet" onClick={() => setMode('view')}>Leave it as it is</button>
          </p>
        </div>
      )}
    </div>
  )
}
