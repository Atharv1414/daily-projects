import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/atkinson-hyperlegible-next'
import '@fontsource/ibm-plex-mono/400.css'
import '@fontsource/ibm-plex-mono/500.css'
import './styles/main.scss'
import App from './App.jsx'
import { applyTheme, readTheme } from './components/Layout.jsx'

applyTheme(readTheme())
createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>)
