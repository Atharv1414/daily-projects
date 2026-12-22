import { StrictMode } from 'react'
import { hydrateRoot } from 'react-dom/client'
import '@fontsource-variable/bricolage-grotesque/wdth.css'
import '@fontsource-variable/playwrite-fr-moderne'
import './styles/site.scss'
import App from './App.jsx'
import { reportFaults } from './report.js'

reportFaults()
const state = JSON.parse(document.getElementById('state').textContent)
const missing = document.querySelector('[data-page="missing"]')
hydrateRoot(
  document.getElementById('root'),
  <StrictMode><App url={missing ? '/not-found' : window.location.pathname} search={window.location.search} state={state} /></StrictMode>,
)
