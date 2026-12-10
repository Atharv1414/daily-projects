import { inRange, MONTHS, rangeText } from '../lib/months.js'

/** Twelve months in three rows. The table is real, so it reads properly without the colours. */
export default function Calendar({ variety, month }) {
  const rows = [
    ['Sow indoors', variety.sow.indoors, 'indoors'],
    ['Sow outside', variety.sow.outdoors, 'outdoors'],
    ['Harvest', variety.harvest, 'harvest'],
  ].filter(([, range]) => range)
  return (
    <table className="calendar">
      <caption className="visually-hidden">When to sow and harvest {variety.name}</caption>
      <thead>
        <tr>
          <td />
          {MONTHS.map((m, i) => (
            <th key={m} scope="col" className={i + 1 === month ? 'is-now' : undefined}>
              <abbr title={m}>{m[0]}</abbr>
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map(([label, range, kind]) => (
          <tr key={kind}>
            <th scope="row">
              {label}
              <span className="calendar__text">{rangeText(range)}</span>
            </th>
            {MONTHS.map((m, i) => (
              <td key={m} className={inRange(range, i + 1) ? `is-on is-on--${kind}` : undefined}>
                <span className="visually-hidden">{inRange(range, i + 1) ? 'yes' : 'no'}</span>
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
