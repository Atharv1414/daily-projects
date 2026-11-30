import { useEffect, useRef, useState } from 'react'
import { Link, useRouter } from '../lib/router.jsx'

let navigatedOnce = false

const NAV = [
  ['/', 'Listen'],
  ['/schedule', 'Schedule'],
  ['/shows', 'Shows'],
  ['/my-week', 'My week'],
  ['/promises', 'Our promises'],
  ['/get-involved', 'Get involved'],
]

function isCurrent(href, path) {
  return href === '/' ? path === '/' : path === href || path.startsWith(`${href}/`)
}

export function Header() {
  const { path } = useRouter()
  const [open, setOpen] = useState(false)
  const close = () => setOpen(false)
  return (
    <header className="masthead">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <div className="masthead__inner">
        <Link to="/" className="wordmark" onClick={close}>
          <svg className="wordmark__mast" viewBox="0 0 32 40" aria-hidden="true">
            <path d="M16 6 L8 38 M16 6 L24 38 M11 26 H21 M10 32 H22" />
            <path className="wordmark__wave" d="M6 8 a12 12 0 0 1 0-6 M26 2 a12 12 0 0 1 0 6 M2 11 a18 18 0 0 1 0-12 M30 -1 a18 18 0 0 1 0 12" />
          </svg>
          <span className="wordmark__name">Wharrowdale Radio</span>
          <span className="wordmark__freq">97.1 FM</span>
        </Link>
        <button className="menu-toggle" aria-expanded={open} aria-controls="site-nav" onClick={() => setOpen((o) => !o)}>
          Menu
        </button>
        <nav id="site-nav" aria-label="Main" className={open ? 'nav nav--open' : 'nav'}>
          <ul>
            {NAV.map(([href, label]) => (
              <li key={href}>
                <Link to={href} aria-current={isCurrent(href, path) ? 'page' : undefined} onClick={close}>
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="footer">
      <div className="footer__inner">
        <p className="footer__station">
          Wharrowdale Radio · 97.1 FM and online · Unit 4, Dyehouse Yard, Wharrowdale
        </p>
        <p className="footer__notice">
          Wharrowdale Radio, its town, presenters, bands and listeners are invented for a portfolio project. This site sends nothing anywhere: forms stay in
          your browser, and “My week” is saved only on this device.
        </p>
      </div>
    </footer>
  )
}

/** Moves focus to the page heading after navigation, so screen-reader users hear where they landed. */
export function Page({ title, children, className = '' }) {
  const heading = useRef(null)
  const { path } = useRouter()
  useEffect(() => {
    document.title = `${title} · Wharrowdale Radio 97.1`
  }, [title])
  useEffect(() => {
    if (navigatedOnce) heading.current?.focus({ preventScroll: true })
    navigatedOnce = true
    window.scrollTo?.(0, 0)
  }, [path])
  return (
    <main id="main" className={`page ${className}`}>
      {children(heading)}
    </main>
  )
}
