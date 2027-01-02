import { useEffect } from 'react'
import { Layout } from './components/Layout.jsx'
import { useApi } from './lib/api.js'
import { Link, RouterProvider, useRouter } from './lib/router.jsx'
import { ShipContext } from './lib/ship.js'
import { Book } from './pages/Book.jsx'
import { Deck } from './pages/Deck.jsx'
import { Home } from './pages/Home.jsx'
import { Islands } from './pages/Islands.jsx'
import { Sailings } from './pages/Sailings.jsx'
import { YourBooking } from './pages/YourBooking.jsx'

const ROUTES = {
  '/': ['Will it fit?', Home],
  '/sailings': ['Sailings', Sailings],
  '/book': ['Book a place', Book],
  '/deck': ['How the deck works', Deck],
  '/islands': ['The islands', Islands],
  '/booking': ['Your booking', YourBooking],
}

function NotFound() {
  return (
    <div className="page wrap">
      <h1 tabIndex={-1}>Wrong pier</h1>
      <p className="lead">There is nothing at this address.</p>
      <Link className="button" to="/sailings">See the sailings</Link>
    </div>
  )
}

function Pages() {
  const { path } = useRouter()
  const [title, Page] = ROUTES[path] ?? ['Not found', NotFound]
  const ship = useApi('/ship')
  useEffect(() => {
    document.title = `${title} | Hestray Ferries`
  }, [title])
  return (
    <ShipContext.Provider value={ship}>
      <Layout>
        <Page />
      </Layout>
    </ShipContext.Provider>
  )
}

export default function App() {
  return (
    <RouterProvider>
      <Pages />
    </RouterProvider>
  )
}
