import { LEVELS, WHEN, filterCourses, readBookings, sessions, shortDay, ukToday } from '../lib/classes.js'
import { readChoice } from '../lib/forme.js'
import { buildHash, setQuery } from '../lib/router.js'

function Filter({ label, options, value, onChange }) {
  return (
    <div className="switch" role="group" aria-label={label}>
      {Object.entries(options).map(([id, name]) => <button key={id} type="button" aria-pressed={value === id} onClick={() => onChange(id === 'all' ? undefined : id)}>{name}</button>)}
    </div>
  )
}

export default function Classes({ query }) {
  const when = readChoice(WHEN, query.when, 'all')
  const level = readChoice(LEVELS, query.level, 'all')
  const shown = filterCourses(when, level)
  const today = ukToday()
  const bookings = readBookings()
  return (
    <>
      <header className="page-head">
        <h1 tabIndex={-1}>Classes</h1>
        <p>Small groups, one teacher, no screens. Type, ink, paper and an apron are in the price.</p>
        <div className="filters">
          <Filter label="When" options={WHEN} value={when} onChange={(v) => setQuery('/classes', { ...query, when: v })} />
          <Filter label="Experience" options={LEVELS} value={level} onChange={(v) => setQuery('/classes', { ...query, level: v })} />
        </div>
        <p role="status">{shown.length === 1 ? '1 class' : `${shown.length} classes`}</p>
      </header>
      {shown.length === 0 && (
        <div className="empty">
          <h2>Nothing fits that</h2>
          <p>Evening classes are for beginners only at the moment. Weekends have the most for people who have set type before.</p>
          <a className="button" href="#/classes">Show every class</a>
        </div>
      )}
      <div className="courses">
        {shown.map((course) => (
          <article key={course.id} className="course">
            <div className="course__head">
              <h2>{course.name}</h2>
              <p className="course__line">{course.line}</p>
            </div>
            <div className="course__body">
              <p>{course.text}</p>
              <p><b>Bring:</b> {course.bring}</p>
              {course.level === 'set' && <p className="course__level">For people who have done First Forme, or have set type somewhere else.</p>}
            </div>
            <div className="course__dates">
              <p><b>£{course.price}</b>{course.per ? ` a ${course.per}` : ''}, {course.time}</p>
              <ul>
                {sessions(course, today, bookings).map((s) => (
                  <li key={s.day}>
                    {s.left > 0
                      ? <a href={buildHash('/book', { class: course.id, day: s.day })}>{shortDay(s.day)} <span>{s.left} left</span><span className="visually-hidden">, book {course.name}</span></a>
                      : <span className="full">{shortDay(s.day)} <span>full</span></span>}
                  </li>
                ))}
              </ul>
            </div>
          </article>
        ))}
      </div>
    </>
  )
}
