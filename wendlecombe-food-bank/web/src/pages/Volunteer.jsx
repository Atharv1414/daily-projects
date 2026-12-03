import { useState } from 'react'
import { ApiError, paths, request } from '../api.js'
import { Page } from '../components/Layout.jsx'
import { setSearchParam, useSearchParam } from '../router.jsx'
import PackTab from './volunteer/PackTab.jsx'
import StockTab from './volunteer/StockTab.jsx'
import WeighInTab from './volunteer/WeighInTab.jsx'

const KEY = 'wfb-volunteer-session'
const TABS = [
  ['pack', 'Pack parcels'],
  ['weigh', 'Weigh in donations'],
  ['stock', 'Stock check'],
]

function loadSession() {
  try {
    return JSON.parse(window.sessionStorage.getItem(KEY)) ?? null
  } catch {
    return null
  }
}

function saveSession(session) {
  try {
    if (session) window.sessionStorage.setItem(KEY, JSON.stringify(session))
    else window.sessionStorage.removeItem(KEY)
  } catch {
    // Private browsing: the session simply lasts until the page is closed.
  }
}

function SignIn({ onSignedIn }) {
  const [token, setToken] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const submit = async (event) => {
    event.preventDefault()
    if (!token.trim()) {
      setError('Enter the volunteer code from the rota sheet.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const { role } = await request(paths.whoami(), { token: token.trim() })
      onSignedIn({ token: token.trim(), role })
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? 'That code was not recognised.' : err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="signin panel" onSubmit={submit} noValidate>
      <h2>Sign in for your shift</h2>
      <p>
        Demo codes: <code>wendlecombe-demo-volunteer</code> or <code>wendlecombe-demo-coordinator</code>.
      </p>
      <label htmlFor="token">Volunteer code</label>
      <input
        id="token"
        type="password"
        autoComplete="off"
        value={token}
        onChange={(e) => setToken(e.target.value)}
        aria-invalid={error ? 'true' : undefined}
        aria-describedby={error ? 'token-error' : undefined}
      />
      {error && (
        <p id="token-error" className="field-error">
          {error}
        </p>
      )}
      <button type="submit" className="button" disabled={busy}>
        {busy ? 'Checking…' : 'Sign in'}
      </button>
    </form>
  )
}

export default function Volunteer() {
  const [session, setSession] = useState(loadSession)
  const tabParam = useSearchParam('tab')
  const tab = TABS.some(([t]) => t === tabParam) ? tabParam : 'pack'
  const signIn = (s) => {
    saveSession(s)
    setSession(s)
  }
  const signOut = () => {
    saveSession(null)
    setSession(null)
  }
  return (
    <Page
      title="Volunteer desk"
      kicker="For the Mill Lane team"
      lede="Pack parcels from today’s referrals, weigh in donations and check what is about to go out of date."
    >
      {!session ? (
        <SignIn onSignedIn={signIn} />
      ) : (
        <>
          <div className="desk-bar">
            <p>
              Signed in as a <strong>{session.role}</strong>.
            </p>
            <button type="button" className="link-button" onClick={signOut}>
              Sign out
            </button>
          </div>
          <div className="tabs" role="tablist" aria-label="Volunteer tasks">
            {TABS.map(([id, label]) => (
              <button
                key={id}
                type="button"
                role="tab"
                id={`tab-${id}`}
                aria-selected={tab === id}
                aria-controls={`panel-${id}`}
                tabIndex={tab === id ? 0 : -1}
                className="tabs__tab"
                onClick={() => setSearchParam('tab', id === 'pack' ? null : id)}
                onKeyDown={(e) => {
                  const i = TABS.findIndex(([t]) => t === tab)
                  const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
                  if (!step) return
                  const next = TABS[(i + step + TABS.length) % TABS.length][0]
                  setSearchParam('tab', next === 'pack' ? null : next)
                  document.getElementById(`tab-${next}`)?.focus()
                }}
              >
                {label}
              </button>
            ))}
          </div>
          <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="tabs__panel">
            {tab === 'pack' && <PackTab session={session} />}
            {tab === 'weigh' && <WeighInTab session={session} />}
            {tab === 'stock' && <StockTab session={session} />}
          </div>
        </>
      )}
    </Page>
  )
}
