import { useEffect, useRef } from 'react'
import { Link, useRouter } from '../lib/router.jsx'
import { useTheme } from '../lib/useTheme.js'

const PAGES = [
  ['/walk', 'Walk it'],
  ['/hedge', 'The hedge'],
  ['/visit', 'Visit'],
]

export default function Shell({ title, children }) {
  const { path } = useRouter()
  const { dark, toggle } = useTheme()
  const main = useRef(null)
  const first = useRef(true)

  useEffect(() => {
    document.title = title === 'Turnagain' ? 'Turnagain: a hedge maze that changes every morning' : `${title} | Turnagain`
  }, [title])

  useEffect(() => {
    // After a page change, start reading from the new page, not from the link that was clicked.
    if (first.current) first.current = false
    else main.current?.focus({ preventScroll: true })
  }, [path])

  return (
    <>
      <a className="skip" href="#main">Skip to the page</a>
      <header className="top">
        <Link to="/" className="top__name">
          <svg viewBox="-12 -12 24 24" aria-hidden="true">
            <path d="M3 10.6A11 11 0 1 0 -3 10.6M-6.6 -2.6A7 7 0 1 0 0 -7M0 3V11" />
            <circle r="2.2" />
          </svg>
          Turnagain
        </Link>
        <nav aria-label="Main">
          <ul>
            {PAGES.map(([to, name]) => (
              <li key={to}><Link to={to}>{name}</Link></li>
            ))}
            <li><Link to="/book" className="button button--small">Book a day</Link></li>
          </ul>
        </nav>
        <button type="button" className="top__theme" onClick={toggle}>
          {dark ? 'Daylight' : 'Lantern light'}
        </button>
      </header>
      <main id="main" ref={main} tabIndex={-1}>{children}</main>
      <footer className="foot">
        <p className="foot__name">Turnagain Maze</p>
        <p>Cold Aston Lane, near Leominster, Herefordshire</p>
        <p>
          Turnagain is not a real place. This is a portfolio project by Atharv Patil: nothing you type is sent anywhere, no
          booking is made and no money is taken.
        </p>
        <ul>
          <li><Link to="/visit">Opening times and prices</Link></li>
          <li><Link to="/walk">Walk the maze</Link></li>
          <li><a href="https://github.com/Atharv1414/daily-projects/tree/main/turnagain-maze">How this site was made</a></li>
        </ul>
      </footer>
    </>
  )
}
