import { mazeOn } from '../maze/day.js'
import { dayMonth, shortDay } from '../visit/calendar.js'
import Level from './Level.jsx'
import MazePlan from './MazePlan.jsx'

/** The next open days side by side, each with its own maze. */
export default function DayStrip({ days, today, selected, onSelect }) {
  return (
    <ul className="strip" aria-label="Choose a day">
      {days.map((date) => {
        const maze = mazeOn(date)
        return (
          <li key={date}>
            <button type="button" className="strip__day" aria-pressed={date === selected} onClick={() => onSelect(date)}>
              <MazePlan maze={maze} small />
              <span className="strip__text">
                <strong>{date === today ? 'Today' : shortDay(date)}</strong> {dayMonth(date)}
                <Level level={maze.level} />
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
