import { createHash, randomBytes, timingSafeEqual } from 'node:crypto'

const SESSION_MS = 14 * 60 * 60_000 // one long working day
const sha = (s) => createHash('sha256').update(String(s)).digest()

/**
 * One shared staff password and server-side sessions. Only a hash of each session token is stored,
 * mixed with the password, so changing the password signs everyone out.
 */
export function createStaff({ db, password, now = () => Date.now() }) {
  const key = (token) => sha(`${token}\n${password}`).toString('hex')
  return {
    maxAge: SESSION_MS / 1000,
    signIn(attempt) {
      if (!password || !timingSafeEqual(sha(attempt), sha(password))) return null
      const token = randomBytes(32).toString('base64url')
      db.prepare('DELETE FROM sessions WHERE expires_at < ?').run(now())
      db.prepare('INSERT INTO sessions (token_hash, expires_at) VALUES (?, ?)').run(key(token), now() + SESSION_MS)
      return token
    },
    isSignedIn: (token) => Boolean(token && db.prepare('SELECT 1 FROM sessions WHERE token_hash = ? AND expires_at > ?').get(key(token), now())),
    signOut: (token) => token && db.prepare('DELETE FROM sessions WHERE token_hash = ?').run(key(token)),
  }
}
