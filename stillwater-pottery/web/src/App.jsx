import { useCallback, useEffect, useState } from 'react'

import Footer from './components/Footer.jsx'
import { readState, writeState } from './lib/urlState.js'
import Diary from './pages/Diary.jsx'
import Glazes from './pages/Glazes.jsx'
import Planner from './pages/Planner.jsx'
import Studio from './pages/Studio.jsx'

const PAGES = [
  { route: 'studio', label: 'The studio' },
  { route: 'planner', label: 'Firing planner' },
  { route: 'glazes', label: 'Glaze library' },
  { route: 'diary', label: 'Kiln diary' },
]

const TITLES = {
  studio: 'Stillwater Pottery · Hebble Mill',
  planner: 'Firing planner · Stillwater Pottery',
  glazes: 'Glaze library · Stillwater Pottery',
  diary: 'Kiln diary · Stillwater Pottery',
}

export default function App() {
  const [state, setState] = useState(() => readState())

  useEffect(() => {
    const onHashChange = () => setState(readState())
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  useEffect(() => {
    document.title = TITLES[state.route] ?? TITLES.studio
  }, [state.route])

  const go = useCallback((changes) => {
    setState((current) => {
      const next = { ...current, ...changes }
      const hash = writeState(next)
      if (window.location.hash !== hash) window.history.pushState(null, '', hash)
      return next
    })
  }, [])

  return (
    <div className="shell">
      <a className="skip" href="#main">
        Skip to the content
      </a>
      <header className="rail">
        <a
          className="rail__mark"
          href="#/studio"
          onClick={(event) => {
            event.preventDefault()
            go({ route: 'studio' })
          }}
        >
          <svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true">
            <path d="M6 24 Q6 11 15 5 Q24 11 24 24 Z" fill="none" stroke="currentColor" strokeWidth="1.6" />
            <path d="M9 24 Q9 15 15 10 Q21 15 21 24" fill="none" stroke="var(--celadon)" strokeWidth="1.4" />
            <line x1="4" y1="24.8" x2="26" y2="24.8" stroke="currentColor" strokeWidth="1.6" />
          </svg>
          <span>
            Stillwater
            <br />
            Pottery
          </span>
        </a>
        <p className="rail__where">
          Hebble Mill, Yorkshire
          <br />
          Open studio: Tue–Sun, 10–8
        </p>
        <nav className="rail__nav" aria-label="Sections">
          {PAGES.map((page) => (
            <a
              key={page.route}
              className="rail__link"
              href={`#/${page.route}`}
              aria-current={state.route === page.route ? 'page' : undefined}
              onClick={(event) => {
                event.preventDefault()
                go({ route: page.route })
              }}
            >
              {page.label}
            </a>
          ))}
        </nav>
      </header>

      <main id="main">
        {state.route === 'studio' && <Studio onGo={(route) => go({ route })} />}
        {state.route === 'planner' && (
          <Planner
            programme={state.programme}
            cone={state.cone}
            onChange={(changes) => go({ route: 'planner', ...changes })}
          />
        )}
        {state.route === 'glazes' && (
          <Glazes
            cone={state.cone}
            under={state.under}
            over={state.over}
            onChange={(changes) => go({ route: 'glazes', ...changes })}
          />
        )}
        {state.route === 'diary' && (
          <Diary kiln={state.kiln} onChange={(changes) => go({ route: 'diary', ...changes })} />
        )}
        <Footer />
      </main>
    </div>
  )
}
