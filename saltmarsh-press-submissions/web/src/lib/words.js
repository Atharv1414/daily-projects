// The same limits and the same word rule as the API (models.py), so the counter on the form
// agrees with what the server will accept.
export const LIMITS = {
  pitch: { min: 15, max: 300 },
  opening: { min: 150, max: 3000 },
  words: { min: 40000, max: 180000 },
}

const WORD = /[\p{L}\p{N}_'’-]+/gu

export function countWords(text) {
  return (text.match(WORD) ?? []).length
}

export function lengthNote(text, { min, max }) {
  const n = countWords(text)
  if (n === 0) return { n, tone: 'quiet', text: `${min}–${max.toLocaleString('en-GB')} words` }
  if (n < min) return { n, tone: 'short', text: `${n} words: ${min - n} more to go` }
  if (n > max) return { n, tone: 'long', text: `${n.toLocaleString('en-GB')} words: ${n - max} over` }
  return { n, tone: 'ok', text: `${n.toLocaleString('en-GB')} words` }
}

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

/** Errors for one step of the form, keyed by field. Empty object means the step is done. */
export function stepErrors(step, draft, windows = []) {
  const e = {}
  if (step === 'book') {
    if (!draft.window) e.window = 'Choose a submission window.'
    if (!draft.title?.trim()) e.title = 'Give the book a title, even a working one.'
    const window = windows.find((w) => w.id === draft.window)
    if (!draft.genre) e.genre = 'Choose the kind of book it is.'
    else if (window && !window.genres.includes(draft.genre)) e.genre = 'This window is not open to that kind of book.'
    const words = Number(draft.words)
    if (!draft.words) e.words = 'Tell us roughly how long the finished book is.'
    else if (!Number.isInteger(words) || words < LIMITS.words.min || words > LIMITS.words.max)
      e.words = 'We read finished books of 40,000 to 180,000 words.'
    const p = countWords(draft.pitch ?? '')
    if (p < LIMITS.pitch.min) e.pitch = `Tell us a little more: at least ${LIMITS.pitch.min} words.`
    else if (p > LIMITS.pitch.max) e.pitch = `Keep the pitch to ${LIMITS.pitch.max} words (it has ${p}).`
  }
  if (step === 'pages') {
    const n = countWords(draft.opening ?? '')
    if (n < LIMITS.opening.min) e.opening = `Paste at least ${LIMITS.opening.min} words of your opening.`
    else if (n > LIMITS.opening.max) e.opening = `Send no more than ${LIMITS.opening.max.toLocaleString('en-GB')} words (this is ${n.toLocaleString('en-GB')}).`
  }
  if (step === 'check') {
    if (!draft.author_name?.trim()) e.author_name = 'Tell us your name.'
    if (!EMAIL.test(draft.email ?? '')) e.email = 'Enter an email address like name@example.com.'
    if (!draft.consent) e.consent = 'Please confirm the work is yours and unpublished.'
  }
  return e
}

export const STEPS = [
  { id: 'book', label: 'The book' },
  { id: 'pages', label: 'Opening pages' },
  { id: 'check', label: 'You, and send' },
]
