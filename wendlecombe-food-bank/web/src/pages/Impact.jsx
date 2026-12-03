import { paths, useResource } from '../api.js'
import { ShareBars, WeeklyBars } from '../components/Charts.jsx'
import { ErrorNote, Loading, Page } from '../components/Layout.jsx'
import { formatDate, formatKg, formatNumber, formatPercent } from '../lib/format.js'

export default function Impact() {
  const stats = useResource(paths.stats())
  const s = stats.data
  return (
    <Page
      title="Our year, week by week"
      kicker="Impact"
      lede="Figures come straight from the stock system: parcels packed, food received and food we had to throw away."
    >
      {stats.status === 'loading' && <Loading />}
      {stats.status === 'error' && <ErrorNote error={stats.error} onRetry={stats.reload} />}
      {s && (
        <>
          <p className="impact__summary">
            In the twelve weeks to {formatDate(s.as_of)} we packed <strong>{formatNumber(s.totals.parcels)}</strong>{' '}
            parcels for <strong>{formatNumber(s.totals.people)}</strong> people. Wendlecombe gave{' '}
            <strong>{formatKg(s.totals.donated_kg)}</strong> of food, and{' '}
            <strong>{formatPercent(s.totals.waste_rate)}</strong> of it went past its date before we could give it out:
            mostly short-dated surplus from local shops.
          </p>
          <div className="columns">
            <section aria-labelledby="parcels-heading">
              <h2 id="parcels-heading">Parcels each week</h2>
              <WeeklyBars
                rows={s.weeks}
                title="Parcels packed per week"
                series={[{ key: 'parcels', label: 'Parcels', className: 'bar bar--primary' }]}
                unit="Weeks start on Monday; the latest week is still in progress."
              />
            </section>
            <section aria-labelledby="food-heading">
              <h2 id="food-heading">Food in, food wasted (kg)</h2>
              <WeeklyBars
                rows={s.weeks}
                title="Kilograms donated and written off per week"
                series={[
                  { key: 'donated_kg', label: 'Given out or still on the shelf', className: 'bar bar--accent' },
                  { key: 'written_off_kg', label: 'Written off', className: 'bar bar--waste' },
                ]}
              />
            </section>
          </div>
          <section aria-labelledby="sources-heading">
            <h2 id="sources-heading">Where the food comes from</h2>
            <ShareBars sources={s.sources} />
          </section>
          <details className="numbers">
            <summary>Show the numbers as a table</summary>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Week starting</th>
                    <th scope="col">Parcels</th>
                    <th scope="col">People</th>
                    <th scope="col">Donated</th>
                    <th scope="col">Written off</th>
                  </tr>
                </thead>
                <tbody>
                  {s.weeks.map((w) => (
                    <tr key={w.week_start}>
                      <th scope="row">{formatDate(w.week_start)}</th>
                      <td>{w.parcels}</td>
                      <td>{w.people}</td>
                      <td>{formatKg(w.donated_kg)}</td>
                      <td>{formatKg(w.written_off_kg)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </Page>
  )
}
