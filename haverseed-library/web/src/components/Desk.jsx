import { useId, useState } from 'react'
import { request, useResource } from '../api.js'
import { longDate } from '../lib/months.js'
import { Loading, Problem } from './Layout.jsx'

function Waiting({ batch, card, onChange }) {
  const id = useId()
  const [test, setTest] = useState({ sown: '50', sprouted: '' })
  const [problem, setProblem] = useState(null)
  const tested = batch.tests.at(-1)

  const send = async (path, body) => {
    setProblem(null)
    try {
      await request(`/batches/${batch.id}/${path}`, { method: 'POST', body, card })
      onChange()
    } catch (error) {
      setProblem(error)
    }
  }
  const record = (event) => {
    event.preventDefault()
    const [sown, sprouted] = [Number(test.sown), Number(test.sprouted)]
    if (test.sprouted.trim() === '' || !Number.isInteger(sprouted) || !Number.isInteger(sown) || sown < 10 || sprouted < 0 || sprouted > sown) {
      setProblem({ message: 'Sow at least 10 seeds, then enter how many of them came up.' })
      return
    }
    send('tests', { sown, sprouted })
  }

  return (
    <li className="desk__batch">
      <h3>{batch.name}</h3>
      <p>
        Batch {batch.id} from {batch.garden}. {batch.packets} packets, harvested {longDate(batch.harvested)}.
      </p>
      {batch.reasons.map((r) => (
        <p key={r} className="desk__warning">
          {r}
        </p>
      ))}
      {tested ? (
        <p>
          <strong>
            {tested.sprouted} of {tested.sown} came up
          </strong>{' '}
          on {longDate(tested.on)}.
        </p>
      ) : (
        <form className="desk__test" onSubmit={record} noValidate>
          <div>
            <label htmlFor={`${id}-sown`}>Seeds sown</label>
            <input id={`${id}-sown`} inputMode="numeric" value={test.sown} onChange={(e) => setTest({ ...test, sown: e.target.value })} />
          </div>
          <div>
            <label htmlFor={`${id}-up`}>Came up</label>
            <input id={`${id}-up`} inputMode="numeric" value={test.sprouted} onChange={(e) => setTest({ ...test, sprouted: e.target.value })} />
          </div>
          <button type="submit" className="button button--line">
            Record test
          </button>
        </form>
      )}
      {problem && <Problem error={problem} />}
      <div className="form__actions">
        <button type="button" className="button" disabled={!tested} onClick={() => send('review', { decision: 'shelve' })}>
          Put on the shelf
        </button>
        <button type="button" className="button button--line" onClick={() => send('review', { decision: 'reject' })}>
          Do not lend
        </button>
      </div>
    </li>
  )
}

export default function Desk({ card }) {
  const { data, error, reload } = useResource('/desk/waiting', card)
  if (error) return <Problem error={error} onRetry={reload} />
  if (!data) return <Loading label="Opening the returns box" />
  return (
    <section className="desk" aria-labelledby="desk-title">
      <h2 id="desk-title">Waiting at the desk</h2>
      <p>Nothing is lent until some of it has been seen to grow.</p>
      {data.length === 0 ? (
        <p>The returns box is empty.</p>
      ) : (
        <ul>
          {data.map((b) => (
            <Waiting key={b.id} batch={b} card={card} onChange={reload} />
          ))}
        </ul>
      )}
    </section>
  )
}
