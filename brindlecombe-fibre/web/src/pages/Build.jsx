import { useMemo } from 'react'
import TimelineChart from '../components/TimelineChart.jsx'
import { useApi } from '../lib/api.js'
import { RULES } from '../lib/businessCase.js'
import { monthName } from '../lib/format.js'
import { Link, useRouter } from '../lib/router.jsx'

export default function Build() {
  const schedule = useApi('/schedule')
  const timeline = useApi('/timeline')
  const town = useApi('/town')
  const { search, navigate } = useRouter()
  const chosen = useMemo(() => new URLSearchParams(search).get('area') ?? 'BC-03', [search])
  const areas = town.data?.areas_detail ?? []
  const area = areas.find((a) => a.code === chosen) ?? areas[0]
  const booked = schedule.data?.filter((m) => m.areas.length) ?? []
  const error = schedule.error || timeline.error || town.error

  return (
    <div className="build">
      <header className="page-head">
        <p className="eyebrow">Build plan</p>
        <h1 tabIndex={-1}>When the diggers come</h1>
        <p className="lede">
          Our civils crews can build two cabinet areas a month. An area gets the first month with a free crew after it
          crosses both lines.
        </p>
      </header>
      {error && (
        <p className="notice notice--error" role="alert">
          {error.message}
        </p>
      )}
      {schedule.data && (
        <section aria-labelledby="months-title">
          <h2 id="months-title">Booked months</h2>
          {booked.length === 0 ? (
            <p>No areas are booked yet.</p>
          ) : (
            <ol className="months">
              {booked.map((m) => (
                <li key={m.month} className="month">
                  <span className="month__name">{monthName(m.month)}</span>
                  <span className="month__crews" role="img" aria-label={`${m.booked} of ${m.capacity} crews booked`}>
                    {Array.from({ length: m.capacity }, (_, i) => (
                      <span key={i} className={`crew${i < m.booked ? ' is-booked' : ''}`} aria-hidden="true" />
                    ))}
                  </span>
                  <span className="month__areas">
                    {m.areas.map((a) => (
                      <Link key={a.code} to={`/areas/${a.code}`}>
                        {a.name}
                      </Link>
                    ))}
                  </span>
                </li>
              ))}
            </ol>
          )}
          <p className="band__intro">
            {schedule.data.length - booked.length} further months have both crews free.
          </p>
        </section>
      )}
      {timeline.data && area && (
        <section aria-labelledby="trend-title">
          <h2 id="trend-title">Pledges week by week</h2>
          <label htmlFor="trend-area" className="select-label">
            Area
          </label>
          <select id="trend-area" value={area.code} onChange={(e) => navigate(`/build?area=${e.target.value}`, { replace: true })}>
            {areas.map((a) => (
              <option key={a.code} value={a.code}>
                {a.name}
              </option>
            ))}
          </select>
          <TimelineChart
            name={area.name}
            weeks={timeline.data.weeks}
            series={timeline.data.series[area.code] ?? timeline.data.weeks.map(() => 0)}
            threshold={Math.ceil(RULES.take_up_threshold * area.premises - 1e-9)}
          />
        </section>
      )}
    </div>
  )
}
