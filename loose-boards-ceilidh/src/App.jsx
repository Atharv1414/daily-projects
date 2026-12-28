import { useEffect, useRef } from 'react'
import Shell from './components/Shell.jsx'
import { findDance } from './dance/dances.js'
import { useLocation } from './lib/router.jsx'
import Band from './pages/Band.jsx'
import Book from './pages/Book.jsx'
import DancePage from './pages/DancePage.jsx'
import Dances from './pages/Dances.jsx'
import Evening from './pages/Evening.jsx'
import Home from './pages/Home.jsx'
import NotFound from './pages/NotFound.jsx'

function pageFor(path) {
  const clean = path.replace(/\/+$/, '') || '/'
  if (clean === '/') return { title: 'Loose Boards Ceilidh Band', view: <Home /> }
  if (clean === '/dances') return { title: 'The dances', view: <Dances /> }
  if (clean === '/evening') return { title: 'Plan your evening', view: <Evening /> }
  if (clean === '/band') return { title: 'The band and the hall', view: <Band /> }
  if (clean === '/book') return { title: 'Ask for a date', view: <Book /> }
  const dance = findDance(clean.match(/^\/dances\/([a-z]+)$/)?.[1])
  if (dance) return { title: dance.name, view: <DancePage key={dance.id} dance={dance} /> }
  return { title: 'Page not found', view: <NotFound /> }
}

export default function App() {
  const { path } = useLocation()
  const { title, view } = pageFor(path)
  const main = useRef(null)
  const first = useRef(true)

  useEffect(() => {
    document.title = path === '/' ? title : `${title} · Loose Boards`
    if (first.current) {
      first.current = false
      return
    }
    // A new page: start at the top and tell screen readers where they are.
    window.scrollTo(0, 0)
    main.current?.focus({ preventScroll: true })
  }, [path, title])

  return (
    <Shell path={path} mainRef={main}>
      {view}
    </Shell>
  )
}
