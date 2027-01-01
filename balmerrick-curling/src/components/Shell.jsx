import { useEffect, useRef } from 'react'
import { Link, useRouter } from '../lib/router.jsx'
import { useTheme } from '../lib/useTheme.js'

const PAGES = [['/play', 'Last stone'], ['/ice', 'The ice'], ['/league', 'League']]

const Mark = () => (
  <svg className="top__mark" viewBox="-10 -10 20 20" aria-hidden="true">
    <circle r="10" className="top__mark-a" /><circle r="6.6" className="top__mark-b" /><circle r="3.4" className="top__mark-c" />
  </svg>
)

export default function Shell({ title, children }) {
  const { path } = useRouter()
  const { dark, toggle } = useTheme()
  const main = useRef(null)
  const first = useRef(true)

  useEffect(() => {
    document.title = path === '/' ? 'Balmerrick Curling Club' : `${title} | Balmerrick Curling Club`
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
        <Link to="/" className="top__name"><Mark />Balmerrick</Link>
        <nav aria-label="Main">
          <ul>
            {PAGES.map(([to, name]) => <li key={to}><Link to={to}>{name}</Link></li>)}
            <li><Link to="/try" className="top__try">Come and try</Link></li>
          </ul>
        </nav>
        <button type="button" className="top__theme" onClick={toggle}>{dark ? 'Lights on' : 'Lights down'}</button>
      </header>
      <main id="main" ref={main} tabIndex={-1}>{children}</main>
      <footer className="foot">
        <p className="foot__name">Good curling.</p>
        <div>
          <p>Balmerrick, its curling club and everyone in its league are made up. This is a portfolio project by Atharv Patil: nothing you type is sent anywhere, no place is booked and no money is taken.</p>
          <p><a href="https://github.com/Atharv1414/daily-projects/tree/main/balmerrick-curling">How this site was made</a></p>
        </div>
      </footer>
    </>
  )
}
