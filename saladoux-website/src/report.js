import { api } from './api.js'

let told = false

/** Tells the server that a page broke, once per visit, because nobody else would. Faults in browser extensions are left out. */
export function report(error) {
  if (told || !String(error?.stack).includes(window.location.origin)) return
  told = true
  api('/problem', { method: 'POST', body: { where: window.location.pathname, what: error.stack } }).catch(() => {})
}

export function reportFaults() {
  window.addEventListener('error', (e) => report(e.error))
  window.addEventListener('unhandledrejection', (e) => report(e.reason))
}
