import Layout from './components/Layout.jsx'
import { RouterProvider, useRouter } from './lib/router.jsx'
import Coop from './pages/Coop.jsx'
import Home from './pages/Home.jsx'
import NotFound from './pages/NotFound.jsx'
import Riders from './pages/Riders.jsx'
import Send from './pages/Send.jsx'
import Track from './pages/Track.jsx'

const TITLES = {
  '/': 'Steepside Cargo Co-op: cargo-bike couriers in Kelderby',
  '/send': 'Send a parcel · Steepside',
  '/track': 'Track a parcel · Steepside',
  '/riders': 'Riders’ board · Steepside',
  '/co-op': 'The co-op · Steepside',
}

export function Routes() {
  const { path } = useRouter()
  const track = /^\/track\/([^/]+)\/?$/.exec(path)
  let page
  if (path === '/') page = <Home />
  else if (path === '/send') page = <Send />
  else if (path === '/track') page = <Track key="form" />
  else if (track) page = <Track key={track[1]} code={decodeURIComponent(track[1])} />
  else if (path === '/riders') page = <Riders />
  else if (path === '/co-op') page = <Coop />
  else page = <NotFound />
  document.title = TITLES[track ? '/track' : path] ?? 'Page not found · Steepside'
  return <Layout>{page}</Layout>
}

export default function App() {
  return (
    <RouterProvider>
      <Routes />
    </RouterProvider>
  )
}
