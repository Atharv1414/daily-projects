import { Footer, Header } from './components/Layout.jsx'
import Give from './pages/Give.jsx'
import Help from './pages/Help.jsx'
import Home from './pages/Home.jsx'
import Impact from './pages/Impact.jsx'
import NotFound from './pages/NotFound.jsx'
import Volunteer from './pages/Volunteer.jsx'
import { useLocation } from './router.jsx'

const ROUTES = { '/': Home, '/give': Give, '/help': Help, '/impact': Impact, '/volunteer': Volunteer }

export default function App() {
  const { path } = useLocation()
  const View = ROUTES[path.replace(/\/+$/, '') || '/'] ?? NotFound
  return (
    <>
      <Header />
      <View />
      <Footer />
    </>
  )
}
