import { clock, DAY_NAMES, londonParts, status, WEEK } from '../lib/hours.js'
import { useShop } from '../shop.jsx'

export function OpenStatus() {
  const { now, cafe } = useShop()
  const { open, label } = status(now, cafe.closures)
  return <p className={`open${open ? ' open--yes' : ''}`}><span className="open__dot" aria-hidden="true" />{label}</p>
}

export function Hours() {
  const today = londonParts(useShop().now).weekday
  return (
    <dl className="hours">
      {[1, 2, 3, 4, 5, 6, 7].map((d) => (
        <div key={d} className={d === today ? 'hours__today' : undefined}>
          <dt>{DAY_NAMES[d]}</dt>
          <dd>{WEEK[d] ? `${clock(WEEK[d][0])} to ${clock(WEEK[d][1])}` : 'Closed'}</dd>
        </div>
      ))}
    </dl>
  )
}
