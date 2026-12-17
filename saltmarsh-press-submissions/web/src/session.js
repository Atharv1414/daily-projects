// Reader and editor tokens are kept for this tab only, never in localStorage.
const KEY = 'saltmarsh.token'

export function savedToken() {
  return window.sessionStorage.getItem(KEY) ?? ''
}

export function saveToken(token) {
  if (token) window.sessionStorage.setItem(KEY, token)
  else window.sessionStorage.removeItem(KEY)
}

const DRAFT = 'saltmarsh.draft'

export function loadDraft() {
  try {
    return JSON.parse(window.sessionStorage.getItem(DRAFT) ?? '{}')
  } catch {
    return {}
  }
}

export function saveDraft(draft) {
  window.sessionStorage.setItem(DRAFT, JSON.stringify(draft))
}

export function clearDraft() {
  window.sessionStorage.removeItem(DRAFT)
}
