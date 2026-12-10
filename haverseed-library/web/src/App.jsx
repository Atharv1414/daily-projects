import { Footer, Header } from './components/Layout.jsx'
import Borrow from './pages/Borrow.jsx'
import Card from './pages/Card.jsx'
import Catalogue from './pages/Catalogue.jsx'
import Guide from './pages/Guide.jsx'
import Home from './pages/Home.jsx'
import NotFound from './pages/NotFound.jsx'
import Variety from './pages/Variety.jsx'
import { useLocation } from './router.jsx'

const ROUTES = { '/': Home, '/seeds': Catalogue, '/saving': Guide, '/borrow': Borrow, '/card': Card }

export default function App() {
  const { path } = useLocation()
  const clean = path.replace(/\/+$/, '') || '/'
  const slug = clean.match(/^\/seeds\/([a-z0-9-]+)$/)?.[1]
  const View = ROUTES[clean] ?? NotFound
  return (
    <>
      <Header />
      {slug ? <Variety key={slug} slug={slug} /> : <View />}
      <Footer />
    </>
  )
}
