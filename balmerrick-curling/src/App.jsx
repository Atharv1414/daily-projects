import Shell from './components/Shell.jsx'
import { Link, RouterProvider, useRouter } from './lib/router.jsx'
import Home from './pages/Home.jsx'
import Ice from './pages/Ice.jsx'
import League from './pages/League.jsx'
import Play from './pages/Play.jsx'
import Try from './pages/Try.jsx'

const PAGES = {
  '/': ['Home', Home],
  '/play': ['Last stone', Play],
  '/ice': ['The ice', Ice],
  '/league': ['Tuesday league', League],
  '/try': ['Come and try', Try],
}

function NotFound() {
  return (
    <section className="lost">
      <h1>That one went through the back</h1>
      <p className="lead">There is no page at this address. <Link to="/">Go back to the rings</Link>.</p>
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
