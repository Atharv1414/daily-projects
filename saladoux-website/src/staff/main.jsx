import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/bricolage-grotesque/wdth.css'
import '../styles/staff.scss'
import Staff from './Staff.jsx'

createRoot(document.getElementById('root')).render(<StrictMode><Staff /></StrictMode>)
