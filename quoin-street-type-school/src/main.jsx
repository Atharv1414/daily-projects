import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/besley'
import '@fontsource-variable/schibsted-grotesk'
import './styles/main.scss'
import App from './App.jsx'

createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>)
