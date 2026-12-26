import { useEffect, useState } from 'react'
import { api } from '../lib/api.js'
import { addDays, clock, londonNow, longDate, shortDate } from '../lib/diary.js'

const PAGE = 14
const PARTS = [['Morning', 0, 48], ['Afternoon', 48, 96]]

/** Two weeks of days, then the free times on the chosen one. */
export default function SlotPicker({ service, staffId, earliest, latest, value, onChange, label = 'Day and time', refresh = 0 }) {
  const [today] = useState(() => londonNow().day)
  const first = earliest ?? today
  const start = value?.day && value.day >= first ? value.day : first
  const [from, setFrom] = useState(() => addDays(first, Math.floor((Date.parse(start) - Date.parse(first)) / 86_400_000 / PAGE) * PAGE))
  const [state, setState] = useState({ query: null, days: [], error: null })
  const [day, setDay] = useState(value?.day ?? null)
  const query = `${service}/${staffId ?? ''}/${from}/${refresh}`

  useEffect(() => {
    let current = true
    api.availability({ service, from, days: PAGE, staffId })
      .then((days) => current && setState({ query, days, error: null }))
      .catch((error) => current && setState({ query, days: [], error }))
    return () => { current = false }
  }, [service, staffId, from, query])

  const allowed = (d) => (!latest || d <= latest)
  const days = state.days.filter((d) => allowed(d.day))
  const chosen = days.find((d) => d.day === day && d.times.length > 0) ?? days.find((d) => d.times.length > 0)
  const loading = state.query !== query
  const name = `time-${service}-${label.replaceAll(' ', '')}`

  return (
    <fieldset className="slots" aria-busy={loading}>
      <legend>{label}</legend>
      <div className="slots__pages">
        <button type="button" className="quiet" disabled={from <= first} onClick={() => setFrom(addDays(from, -PAGE))}>Earlier</button>
        <span>{shortDate(from).number} {shortDate(from).month} to {shortDate(addDays(from, PAGE - 1)).number} {shortDate(addDays(from, PAGE - 1)).month}</span>
        <button type="button" className="quiet" disabled={!allowed(addDays(from, PAGE))} onClick={() => setFrom(addDays(from, PAGE))}>Later</button>
      </div>
      {state.error && <p className="problem" role="alert">{state.error.message}</p>}
      <div className="slots__days">
        {days.map((d) => {
          const { name: weekday, number, month } = shortDate(d.day)
          return (
            <button
              type="button"
              key={d.day}
              disabled={d.times.length === 0}
              aria-pressed={chosen?.day === d.day}
              onClick={() => setDay(d.day)}
            >
              <span>{weekday} </span>
              <strong>{number} </strong>
              <span>{d.times.length === 0 ? 'None' : month}</span>
              {d.times.length > 0 && <span className="visually-hidden">{d.times.length} times free</span>}
            </button>
          )
        })}
      </div>
      {!loading && !state.error && !chosen && <p>Nothing is free in these two weeks. Try “Later”, or choose anyone who is free.</p>}
      {chosen && (
        <div className="slots__times">
          <h2>{longDate(chosen.day)}</h2>
          {PARTS.map(([part, low, high]) => {
            const times = chosen.times.filter((t) => t.start >= low && t.start < high)
            return times.length > 0 && (
              <div key={part} role="group" aria-label={part}>
                <h3>{part}</h3>
                <div className="slots__grid">
                  {times.map((t) => (
                    <label key={t.start}>
                      <input
                        type="radio"
                        name={name}
                        checked={value?.day === chosen.day && value?.start === t.start}
                        onChange={() => onChange({ day: chosen.day, start: t.start })}
                      />
                      <span>{clock(t.start)}</span>
                    </label>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </fieldset>
  )
}
