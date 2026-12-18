import { useEffect, useState } from 'react'

const NAV = [
  ['/river', 'River and power'],
  ['/shares', 'Share offer'],
  ['/fund', 'Community fund'],
  ['/visit', 'Visit'],
]

function storedTheme() {
  try {
    return localStorage.getItem('calderbrook-theme')
  } catch {
    return null
  }
}

/** The screw seen end-on: a spiral in a circle. Drawn once, used as the logo. */
export function Mark({ size = 36 }) {
  return (
    <svg className="mark" width={size} height={size} viewBox="0 0 40 40" aria-hidden="true">
      <circle cx="20" cy="20" r="18" className="mark__ring" />
      <path d="M20 20 m0 -12 a12 12 0 0 1 10.4 6 M20 20 m10.4 6 a12 12 0 0 1 -10.4 6 a12 12 0 0 1 -10.4 -6 M20 20 m-10.4 -6 a12 12 0 0 1 10.4 -6" className="mark__flight" />
      <circle cx="20" cy="20" r="3" className="mark__hub" />
    </svg>
  )
}

export default function Layout({ path, children }) {
  const [theme, setTheme] = useState(storedTheme)
  const [open, setOpen] = useState(false)

  useEffect(() => {
    if (theme) document.documentElement.dataset.theme = theme
    else delete document.documentElement.dataset.theme
  }, [theme])

  useEffect(() => setOpen(false), [path])

  const systemDark = () => window.matchMedia?.('(prefers-color-scheme: dark)').matches
  const current = theme ?? (systemDark() ? 'dark' : 'light')
  const toggle = () => {
    const next = current === 'dark' ? 'light' : 'dark'
    try {
      localStorage.setItem('calderbrook-theme', next)
    } catch {
      // private mode: the choice lasts for this visit
    }
    setTheme(next)
  }

  return (
    <div className="shell">
      <a className="skip" href="#main">Skip to content</a>
      <header className="masthead">
        <a className="brand" href="#/" aria-label="Calderbrook Community Hydro, home">
          <Mark />
          <span className="brand__name">Calderbrook <span>Community Hydro</span></span>
        </a>
        <button type="button" className="masthead__menu" aria-expanded={open} aria-controls="site-nav" onClick={() => setOpen((o) => !o)}>
          Menu
        </button>
        <nav id="site-nav" className={`nav ${open ? 'nav--open' : ''}`} aria-label="Main">
          <ul>
            {NAV.map(([href, label]) => (
              <li key={href}>
                <a href={`#${href}`} aria-current={path === href ? 'page' : undefined}>{label}</a>
              </li>
            ))}
          </ul>
          <button type="button" className="theme" onClick={toggle} aria-label={`Switch to ${current === 'dark' ? 'light' : 'dark'} theme`}>
            <span aria-hidden="true" className={`theme__dot theme__dot--${current}`} />
            {current === 'dark' ? 'Light' : 'Dark'}
          </button>
        </nav>
      </header>
      <main id="main" tabIndex={-1}>{children}</main>
      <footer className="footer">
        <div className="footer__grid">
          <div>
            <p className="footer__name"><Mark size={28} /> Calderbrook Community Hydro Ltd</p>
            <p>A community benefit society generating electricity from the River Calder at Hebble Weir since 2019, owned by 412 members.</p>
          </div>
          <div>
            <h2 className="footer__heading">On this site</h2>
            <ul className="footer__links">
              {NAV.map(([href, label]) => <li key={href}><a href={`#${href}`}>{label}</a></li>)}
            </ul>
          </div>
          <div>
            <h2 className="footer__heading">Please note</h2>
            <p>Calderbrook, Hebbleford and Hebble Weir are not real. This is a portfolio project: no form on this site sends anything anywhere, and nothing here is an offer of shares.</p>
          </div>
        </div>
      </footer>
    </div>
  )
}
