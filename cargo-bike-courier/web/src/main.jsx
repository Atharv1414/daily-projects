import '@fontsource-variable/overpass'
import '@fontsource/overpass-mono/400.css'
import '@fontsource/overpass-mono/600.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles/main.scss'
import App from './App.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
