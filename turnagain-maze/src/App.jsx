import Shell from './components/Shell.jsx'
import { Link, RouterProvider, useRouter } from './lib/router.jsx'
import Book from './pages/Book.jsx'
import Hedge from './pages/Hedge.jsx'
import Home from './pages/Home.jsx'
import Visit from './pages/Visit.jsx'
import Walk from './pages/Walk.jsx'

const ROUTES = {
  '/': ['Turnagain', Home],
  '/walk': ['Walk the maze', Walk],
  '/hedge': ['Hedge and gates', Hedge],
  '/visit': ['Visit', Visit],
  '/book': ['Book a day', Book],
}

function Lost() {
  return (
    <section className="page-head">
      <h1>Dead end</h1>
      <p className="lead">There is no page here. It happens to everybody. <Link to="/">Go back to the way in</Link></p>
    </section>
  )
}

function Page() {
  const { path } = useRouter()
  const [title, View] = ROUTES[path] ?? ['Dead end', Lost]
  return <Shell title={title}><View /></Shell>
}

export default function App() {
  return <RouterProvider><Page /></RouterProvider>
}
