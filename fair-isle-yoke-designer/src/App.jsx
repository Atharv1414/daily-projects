import { useEffect, useRef } from 'react'
import Layout from './components/Layout.jsx'
import { useRoute } from './lib/router.js'
import Basket from './pages/Basket.jsx'
import Designer from './pages/Designer.jsx'
import Home from './pages/Home.jsx'
import NotFound from './pages/NotFound.jsx'
import Tension from './pages/Tension.jsx'
import Visit from './pages/Visit.jsx'
import Yarn from './pages/Yarn.jsx'

const PAGES = {
  '/': [Home, 'Skerravoe Wool Shed'],
  '/design': [Designer, 'Design a yoke'],
  '/yarn': [Yarn, 'Yarn'],
  '/tension': [Tension, 'Tension'],
  '/visit': [Visit, 'Visit the shed'],
  '/basket': [Basket, 'Basket'],
}

export default function App() {
  const { path, query } = useRoute()
  const [Page, title] = PAGES[path] ?? [NotFound, 'Page not found']
  const first = useRef(true)

  useEffect(() => {
    document.title = path === '/' ? title : `${title} · Skerravoe Wool Shed`
    if (first.current) {
      first.current = false
      return
    }
    window.scrollTo(0, 0)
    document.querySelector('h1')?.focus({ preventScroll: true })
  }, [path, title])

  return <Layout path={path}><Page query={query} /></Layout>
}
