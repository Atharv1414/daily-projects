import Shell from './components/Shell.jsx'
import { Link, RouterProvider, useRouter } from './lib/router.jsx'
import Bells from './pages/Bells.jsx'
import Home from './pages/Home.jsx'
import Locking from './pages/Locking.jsx'
import Shift from './pages/Shift.jsx'
import Visit from './pages/Visit.jsx'

const PAGES = {
  '/': ['The frame', Home],
  '/shift': ['A morning shift', Shift],
  '/locking': ['The locking', Locking],
  '/bells': ['Bell codes', Bells],
  '/visit': ['Book a turn', Visit],
}

function NotFound() {
  return (
    <section className="page">
      <h1>This line was lifted</h1>
      <p className="lead">There is no page at this address. <Link to="/">Go back to the box</Link>.</p>
    </section>
  )
}

function Page() {
  const { path } = useRouter()
  const [title, Content] = PAGES[path] ?? ['Not found', NotFound]
  return <Shell title={title}><Content /></Shell>
}

export default function App() {
  return <RouterProvider><Page /></RouterProvider>
}
