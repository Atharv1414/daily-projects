import { useEffect } from 'react'
import Layout from './components/Layout.jsx'
import { match, useRoute } from './lib/router.js'
import Fund from './pages/Fund.jsx'
import Home from './pages/Home.jsx'
import NotFound from './pages/NotFound.jsx'
import River from './pages/River.jsx'
import Shares from './pages/Shares.jsx'
import Visit from './pages/Visit.jsx'

const ROUTES = [
  { path: '/', title: 'Calderbrook Community Hydro', Page: Home },
  { path: '/river', title: 'River and power', Page: River },
  { path: '/shares', title: 'Share offer 2027', Page: Shares },
  { path: '/fund', title: 'Community fund', Page: Fund },
  { path: '/visit', title: 'Visit the weir', Page: Visit },
]

export default function App() {
  const route = useRoute()
  const found = ROUTES.find((r) => match(r.path, route.path))
  const Page = found?.Page ?? NotFound

  useEffect(() => {
    document.title = found ? (found.path === '/' ? found.title : `${found.title} · Calderbrook Community Hydro`) : 'Page not found · Calderbrook Community Hydro'
  }, [found])

  useEffect(() => {
    window.scrollTo?.(0, 0)
    document.getElementById('main')?.focus({ preventScroll: true })
  }, [route.path])

  return (
    <Layout path={route.path}>
      <Page query={route.query} />
    </Layout>
  )
}
