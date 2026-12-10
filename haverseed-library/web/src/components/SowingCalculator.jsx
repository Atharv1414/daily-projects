import { useId, useState } from 'react'
import { longDate } from '../lib/months.js'
import { seedsToSow } from '../lib/sowing.js'

const percent = (x) => `${Math.round(x * 100)}%`

export default function SowingCalculator({ shelf }) {
  const id = useId()
  const [plants, setPlants] = useState(10)
  const best = shelf.reduce((a, b) => (b.germination.now > a.germination.now ? b : a))
  const { germination } = best
  const sow = seedsToSow(plants, germination.now)
  const careful = seedsToSow(plants, germination.low)
  return (
    <section className="sowing" aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`}>How many to sow</h2>
      <label htmlFor={`${id}-plants`}>
        Plants you want: <strong>{plants}</strong>
      </label>
      <input
        id={`${id}-plants`}
        type="range"
        min="1"
        max="30"
        value={plants}
        onChange={(e) => setPlants(Number(e.target.value))}
      />
      <p className="sowing__answer" role="status">
        Sow <strong>{sow}</strong> {sow === 1 ? 'seed' : 'seeds'}
      </p>
      <div className="sowing__tray" aria-hidden="true">
        {Array.from({ length: sow }, (_, i) => (
          <i key={i} className={i < plants ? 'is-up' : undefined} />
        ))}
      </div>
      <p>
        That gives you {plants} or more nine times out of ten.{' '}
        {careful > sow && `If this batch is at the low end of its test, you would need ${careful}.`}
      </p>
      <p className="small">
        Based on batch {best.id}: {germination.sprouted} of {germination.sown} came up on{' '}
        {longDate(germination.tested_on)}, so we expect about {percent(germination.now)} today.
      </p>
    </section>
  )
}
