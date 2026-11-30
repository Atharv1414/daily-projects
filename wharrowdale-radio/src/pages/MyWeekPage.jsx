import { useState } from 'react'
import { Page } from '../components/Layout.jsx'
import SaveButton from '../components/SaveButton.jsx'
import { SHOWS_BY_SLUG, WEEK, toneOf } from '../data/station.js'
import { buildCalendar } from '../lib/ics.js'
import { Link } from '../lib/router.jsx'
import { DAY_NAMES } from '../lib/time.js'

export function downloadFile(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.append(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export default function MyWeekPage({ myWeek }) {
  const [message, setMessage] = useState('')
  const saved = myWeek.slugs.map((s) => SHOWS_BY_SLUG[s]).filter(Boolean)
  const broadcasts = WEEK.filter((b) => myWeek.slugs.includes(b.show.slug))
  const hours = broadcasts.reduce((sum, b) => sum + (b.end - b.start), 0) / 60

  const download = () => {
    const today = new Date().toISOString().slice(0, 10)
    downloadFile('my-week-on-wharrowdale-radio.ics', buildCalendar(broadcasts, { from: today, stampedAt: `${today.replace(/-/g, '')}T000000Z` }), 'text/calendar')
    setMessage(`Downloaded ${broadcasts.length} weekly reminders. Open the file to add them to your calendar.`)
  }

  return (
    <Page title="My week" className="myweek">
      {(heading) => (
        <>
          <header className="page-head">
            <h1 ref={heading} tabIndex={-1}>
              My week
            </h1>
            <p className="page-head__lede">Shows you’ve saved, in the order they go out. They’re kept in this browser only.</p>
          </header>
          {saved.length === 0 ? (
            <div className="empty empty--panel">
              <p>Nothing saved yet. Press “Add to my week” on any show and it’ll appear here, ready to send to your calendar.</p>
              <Link className="button" to="/shows">
                Browse shows
              </Link>
            </div>
          ) : (
            <>
              <div className="myweek__summary">
                <p>
                  <strong>{saved.length}</strong> {saved.length === 1 ? 'show' : 'shows'}, <strong>{hours}</strong> hours a week
                </p>
                <button type="button" className="button" onClick={download}>
                  Download calendar (.ics)
                </button>
              </div>
              <p className="status" role="status">
                {message}
              </p>
              <ol className="listing">
                {broadcasts.map((b) => (
                  <li key={`${b.day}-${b.start}`} className={`listing__item tone--${toneOf(b.show)}`}>
                    <span className="listing__time">
                      {DAY_NAMES[b.day].slice(0, 3)} {b.label}
                    </span>
                    <div className="listing__body">
                      <Link to={`/shows/${b.show.slug}`} className="listing__name">
                        {b.show.name}
                      </Link>
                      <span className="listing__with">{b.show.presenters.join(' & ')}</span>
                    </div>
                    <SaveButton show={b.show} myWeek={myWeek} compact />
                  </li>
                ))}
              </ol>
            </>
          )}
        </>
      )}
    </Page>
  )
}
