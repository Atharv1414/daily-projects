import { useEffect } from 'react'
import Layout from './components/Layout.jsx'
import Designer from './pages/Designer.jsx'
import Home from './pages/Home.jsx'
import NotFound from './pages/NotFound.jsx'
import Quote from './pages/Quote.jsx'
import Timbers from './pages/Timbers.jsx'
import Workshop from './pages/Workshop.jsx'
import { useLocation } from './router.jsx'

const TITLES = { '/': 'Solid timber worktops', '/design': 'Worktop designer', '/timbers': 'Timber guide', '/workshop': 'Lead times' }

export function route(path) {
  const quote = /^\/quote\/([A-Za-z0-9-]{3,20})\/?$/.exec(path)
  if (quote) return { page: 'quote', ref: quote[1].toUpperCase() }
  const pages = { '/': 'home', '/design': 'design', '/timbers': 'timbers', '/workshop': 'workshop' }
  return { page: pages[path.replace(/\/$/, '') || '/'] ?? 'missing' }
}

export default function App() {
  const { path } = useLocation()
  const r = route(path)
  useEffect(() => {
    document.title = `${r.page === 'quote' ? `Quote ${r.ref}` : (TITLES[path] ?? 'Page not found')} · Ashgrove Joinery`
  }, [path, r.page, r.ref])
  useEffect(() => {
    window.scrollTo?.(0, 0)
  }, [r.page])
  const page = {
    home: <Home />,
    design: <Designer />,
    timbers: <Timbers />,
    workshop: <Workshop />,
    quote: <Quote key={r.ref} refCode={r.ref} />,
    missing: <NotFound />,
  }[r.page]
  return <Layout>{page}</Layout>
}
