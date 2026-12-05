import { paths, useResource } from '../api.js'
import CapacityChart from '../components/CapacityChart.jsx'
import { hours, weekLabel } from '../lib/format.js'
import { Link } from '../router.jsx'

export default function Workshop() {
  const weeks = useResource(paths.weeks(0))
  return (
    <div>
      <header className="page-head">
        <p className="eyebrow">Lead times</p>
        <h1>The workshop diary</h1>
        <p className="lede">
          Two of us at the bench, about 110 hours a week between us. Each bar is one week: the dark part is already booked.
        </p>
      </header>
      {weeks.status === 'loading' ? <p className="status status--loading">Opening the diary…</p> : null}
      {weeks.status === 'error' ? (
        <p className="notice notice--error" role="alert">
          {weeks.error.message}{' '}
          <button type="button" className="link-button" onClick={weeks.reload}>
            Try again
          </button>
        </p>
      ) : null}
      {weeks.status === 'ready' ? (
        <>
          <CapacityChart report={weeks.data} />
          <p className="callout">
            Earliest week we can start a new job: <strong>{weekLabel(weeks.data.earliest_offered)}</strong>. Booked over the next twelve
            weeks: {hours(weeks.data.weeks.at(-1)?.cumulative_booked_tenths ?? 0)}.
          </p>
        </>
      ) : null}
      <section className="steps" aria-labelledby="week-title">
        <h2 id="week-title">What happens in your week</h2>
        <ol>
          <li>
            <h3>Monday</h3>
            <p>Boards, already acclimatised for a fortnight, are checked for moisture and laid out to match the grain across joints.</p>
          </li>
          <li>
            <h3>Tuesday to Wednesday</h3>
            <p>Cut to length, joints machined and dry-fitted, sink and hob cut-outs routed from templates.</p>
          </li>
          <li>
            <h3>Thursday to Friday</h3>
            <p>Edges profiled, sanded to 180 grit, oiled. Then wrapped and loaded for delivery the following week.</p>
          </li>
        </ol>
        <p>
          <Link to="/design">Start a drawing</Link> to see which weeks your job fits.
        </p>
      </section>
    </div>
  )
}
