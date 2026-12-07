import { pounds, poundsRounded } from '../lib/money.js'

const COIN = 26 // px per coin column step
const ROW = 58

/**
 * The cost of the same loan from four kinds of lender, drawn as stacks of £10 coins.
 * One coin = £10 of interest; part-coins are drawn as a thin slice. A table with the exact
 * figures sits beside it for screen readers and anyone who prefers numbers.
 */
export default function CostLadder({ rows, amount, months }) {
  if (!rows.length) return null
  const maxCoins = Math.max(...rows.map((r) => r.totalInterest / 1000))
  const width = 560
  const labelWidth = 0
  const scale = Math.min(1, (width - labelWidth - 90) / (Math.max(1, Math.ceil(maxCoins / 4)) * COIN))
  const union = rows.find((r) => r.id === 'union')

  return (
    <figure className="ladder">
      <figcaption className="ladder__caption">
        <span className="ladder__title">What borrowing {poundsRounded(amount * 100)} over {months} months really costs</span>
        <span className="ladder__key"><svg viewBox="0 0 16 16" aria-hidden="true" className="ladder__keycoin"><circle cx="8" cy="8" r="7" /></svg> = £10 of interest</span>
      </figcaption>
      <svg className="ladder__svg" viewBox={`0 0 ${width} ${rows.length * ROW + 8}`} role="img"
        aria-label={`Interest compared: ${rows.map((r) => `${r.name} ${poundsRounded(r.totalInterest)}`).join(', ')}.`}>
        {rows.map((r, i) => {
          const coins = r.totalInterest / 1000
          const whole = Math.floor(coins)
          const stacks = []
          // Coins are stacked four high so long rows stay readable on a phone.
          for (let c = 0; c < whole; c += 1) {
            const col = Math.floor(c / 4)
            const lift = c % 4
            stacks.push(
              <ellipse key={c} cx={20 + col * COIN * scale} cy={ROW * i + 44 - lift * 6} rx={11 * Math.max(scale, 0.55)} ry={5}
                className={`coin coin--${r.id}`} />,
            )
          }
          const part = coins - whole
          const lastCol = Math.floor(whole / 4)
          return (
            <g key={r.id} className={r.id === 'union' ? 'ladder__row is-ours' : 'ladder__row'}>
              <text x="4" y={ROW * i + 18} className="ladder__name">{r.name}</text>
              {stacks}
              {part > 0.05 && (
                <ellipse cx={20 + lastCol * COIN * scale} cy={ROW * i + 44 - (whole % 4) * 6} rx={11 * Math.max(scale, 0.55) * part} ry={5} className={`coin coin--${r.id}`} />
              )}
              <text x={width - 4} y={ROW * i + 50} textAnchor="end" className="ladder__amount">{poundsRounded(r.totalInterest)}</text>
            </g>
          )
        })}
      </svg>
      <table className="ladder__table">
        <caption className="visually-hidden">Exact figures</caption>
        <thead>
          <tr><th scope="col">Lender</th><th scope="col">Interest and fees</th><th scope="col">Total repaid</th><th scope="col">Compared with us</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <th scope="row">{r.name}<span className="ladder__note">{r.note}{r.capped ? ' (hit the 100% cap)' : ''}</span></th>
              <td>{pounds(r.totalInterest)}</td>
              <td>{pounds(r.totalRepaid)}</td>
              <td>{r.id === 'union' ? '–' : extra(r.totalRepaid - union.totalRepaid)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  )
}

/** "+£390.02" when dearer than us, "£2.36 less" when cheaper. */
export function extra(differencePence) {
  return differencePence >= 0 ? `+${pounds(differencePence)}` : `${pounds(-differencePence)} less`
}
