import { useEffect } from 'react'
import { Footer, Header } from './components/Layout.jsx'
import Enquire from './pages/Enquire.jsx'
import Guide from './pages/Guide.jsx'
import Home from './pages/Home.jsx'
import NotFound from './pages/NotFound.jsx'
import PlotDetail from './pages/PlotDetail.jsx'
import Plots from './pages/Plots.jsx'
import { match, useRoute } from './lib/router.js'

const TITLES = { '/': 'Overview', '/plots': 'Plots', '/guide': 'Self-build guide', '/enquire': 'Enquire' }

function page(path, query) {
  if (path === '/') return <Home />
  if (path === '/plots') return <Plots query={query} />
  const plot = match('/plots/:id', path)
  if (plot) return <PlotDetail key={plot.id} id={plot.id} query={query} />
  if (path === '/guide') return <Guide />
  if (path === '/enquire') return <Enquire query={query} />
  return <NotFound />
}

export default function App() {
  const { path, query } = useRoute()

  // Each route is a new "page": update the title, go to the top and move focus to the heading for screen readers.
  useEffect(() => {
    const plot = match('/plots/:id', path)
    document.title = `${plot ? `Plot ${plot.id}` : TITLES[path] ?? 'Not found'} · Harrowfield Lane self-build`
    window.scrollTo?.(0, 0)
    document.querySelector('main h1')?.focus({ preventScroll: true })
  }, [path])

  return (
    <>
      <Header path={path} />
      <main id="main" tabIndex={-1}>{page(path, query)}</main>
      <Footer />
    </>
  )
}
