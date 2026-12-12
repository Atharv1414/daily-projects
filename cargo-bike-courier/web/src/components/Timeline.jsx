import { dayLabel, STATUS_LABEL, timeLabel } from '../lib/format.js'

const STEPS = ['booked', 'claimed', 'picked_up', 'delivered']

/** Delivery progress: every step that has happened, and the ones still to come. */
export default function Timeline({ status, events }) {
  if (status === 'cancelled') {
    const at = events.find((e) => e.status === 'cancelled')?.at
    return (
      <p className="timeline__cancelled">
        Cancelled{at ? ` on ${dayLabel(at)} at ${timeLabel(at)}` : ''}. Nothing will be collected.
      </p>
    )
  }
  const reached = new Map(events.map((e) => [e.status, e.at]))
  const currentIndex = STEPS.indexOf(status)
  return (
    <ol className="timeline">
      {STEPS.map((step, i) => {
        const at = reached.get(step)
        const state = i < currentIndex ? 'done' : i === currentIndex ? 'current' : 'todo'
        return (
          <li key={step} className={`timeline__step timeline__step--${state}`} aria-current={state === 'current' ? 'step' : undefined}>
            <span className="timeline__dot" aria-hidden="true" />
            <span className="timeline__label">{STATUS_LABEL[step]}</span>
            <span className="timeline__time">{at ? `${dayLabel(at)}, ${timeLabel(at)}` : 'Not yet'}</span>
          </li>
        )
      })}
    </ol>
  )
}
