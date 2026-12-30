import { useEffect, useRef } from 'react'
import { Link, useRouter } from '../lib/router.jsx'
import { useTheme } from '../lib/useTheme.js'

const PAGES = [
  ['/shift', 'Work a shift'],
  ['/locking', 'The locking'],
  ['/bells', 'Bell codes'],
]

export default function Shell({ title, children }) {
  const { path } = useRouter()
  const { dark, toggle } = useTheme()
  const main = useRef(null)
  const first = useRef(true)

  useEffect(() => {
    document.title = path === '/' ? 'Ashlode Junction Signal Box' : `${title} | Ashlode Junction`
  }, [title, path])

  useEffect(() => {
    // After a page change, start reading from the new page and not from the link that was clicked.
    if (first.current) first.current = false
    else main.current?.focus({ preventScroll: true })
  }, [path])

  return (
    <>
      <a className="skip" href="#main">Skip to the page</a>
      <header className="top">
        <Link to="/" className="top__plate">Ashlode Junction</Link>
        <nav aria-label="Main">
          <ul>
            {PAGES.map(([to, name]) => <li key={to}><Link to={to}>{name}</Link></li>)}
            <li><Link to="/visit" className="top__book">Book a turn</Link></li>
          </ul>
        </nav>
        <button type="button" className="top__lamp" onClick={toggle}>{dark ? 'Daylight' : 'Light the lamps'}</button>
      </header>
      <main id="main" ref={main} tabIndex={-1}>{children}</main>
      <footer className="foot">
        <p className="foot__plate">Ashlode Junction</p>
        <p>
          Ashlode, its railway and its volunteers are made up. This is a portfolio project by Atharv Patil: nothing you type
          is sent anywhere, no booking is made and no money is taken. The locking follows British practice, but please do not
          run a railway with it.
        </p>
        <p><a href="https://github.com/Atharv1414/daily-projects/tree/main/ashlode-signal-box">How this site was made</a></p>
      </footer>
    </>
  )
}
