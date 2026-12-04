import { formatGbp } from '../lib/costs.js'

export function CostTable({ estimate }) {
  const groups = [...new Set(estimate.lines.map((l) => l.group))]
  return (
    <table className="costs">
      <caption className="visually-hidden">Estimated budget</caption>
      <tbody>
        {groups.map((g) => estimate.lines.filter((l) => l.group === g).map((l, i) => (
          <tr key={`${g}-${l.label}`}>
            <th scope="row">{i === 0 && <span className="costs__group mono">{g}</span>}{l.label}</th>
            <td className="mono">{formatGbp(l.amount)}</td>
          </tr>
        )))}
      </tbody>
      <tfoot>
        <tr>
          <th scope="row">Estimated total</th>
          <td className="mono costs__total">{formatGbp(estimate.total)}</td>
        </tr>
      </tfoot>
    </table>
  )
}

/** Running cash needed by month, one bar per stage; the mortgage pays most stages after they are reached. */
export function StageChart({ stages }) {
  const total = stages.reduce((s, x) => s + x.amount, 0)
  let running = 0
  const rows = stages.map((s) => {
    const start = running
    running += s.amount
    return { ...s, start, end: running }
  })
  return (
    <figure className="stages">
      <ol className="stages__list">
        {rows.map((r) => (
          <li key={r.label} className="stages__row">
            <span className="stages__label">
              <span className="mono">M{String(r.month).padStart(2, '0')}</span> {r.label}
            </span>
            <span className="stages__track" aria-hidden="true">
              <span className="stages__bar" style={{ marginLeft: `${(r.start / total) * 100}%`, width: `${Math.max(0.8, (r.amount / total) * 100)}%` }} />
            </span>
            <span className="mono stages__amount">{formatGbp(r.amount)}</span>
          </li>
        ))}
      </ol>
      <figcaption>Cash drawn by month from plot purchase (M00) to completion. Contingency is held back and not shown.</figcaption>
    </figure>
  )
}
