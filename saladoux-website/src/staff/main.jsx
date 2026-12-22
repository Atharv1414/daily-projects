import { StrictMode, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/bricolage-grotesque/wdth.css'
import '../styles/staff.scss'
import Guard from '../components/Guard.jsx'
import { reportFaults } from '../report.js'
import Staff from './Staff.jsx'

/** A kitchen screen that has crashed has to come back by itself, because nobody may be looking at it. */
function Restart() {
  useEffect(() => {
    const timer = setTimeout(() => window.location.reload(), 5000)
    return () => clearTimeout(timer)
  }, [])
  return <main className="signin"><h1>One moment</h1><p>This screen stopped working and is starting again.</p></main>
}

reportFaults()
createRoot(document.getElementById('root')).render(<StrictMode><Guard fallback={<Restart />}><Staff /></Guard></StrictMode>)
