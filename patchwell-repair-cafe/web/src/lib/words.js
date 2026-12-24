/** Dates, counts and odds, the way a person would say them. */

const day = new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })
const short = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
const at = (iso) => new Date(`${iso}T12:00:00Z`)

export const longDate = (iso) => day.format(at(iso)).replace(',', '')
export const shortDate = (iso) => short.format(at(iso))
export const plural = (n, one, many = `${one}s`) => `${n.toLocaleString('en-GB')} ${n === 1 ? one : many}`

/** "10:30" as "10.30am". */
export function clock(time) {
  const [h, m] = time.split(':').map(Number)
  return `${h % 12 || 12}${m ? `.${String(m).padStart(2, '0')}` : ''}${h < 12 ? 'am' : 'pm'}`
}

/** What the odds mean for somebody deciding whether to make the trip. */
export function verdict({ chance }) {
  if (chance >= 0.85) return 'Nearly always'
  if (chance >= 0.65) return 'Usually'
  if (chance >= 0.4) return 'Could go either way'
  if (chance >= 0.2) return 'Not often'
  return 'Hardly ever'
}

export function evidence({ tried, fixed, low, high }) {
  if (tried === 0) return "We haven't tried one yet, so this is a guess from similar jobs."
  const range = `between ${Math.round(low * 100)}% and ${Math.round(high * 100)}%`
  const record = `We've mended ${fixed} of the ${tried} we've tried`
  return tried < 20 ? `${record}, which isn't many. The real figure is probably ${range}.` : `${record}. The real figure is probably ${range}.`
}

export const OUTCOMES = {
  fixed: { label: 'Mended', long: 'It works again' },
  advice: { label: 'Advice', long: 'Sent home knowing what to do' },
  beyond: { label: 'Beyond us', long: "Couldn't be mended, or not safely" },
}

export const SKILLS = { electrics: 'Electrics', electronics: 'Radios', textiles: 'Knitwear', wood: 'Furniture' }
