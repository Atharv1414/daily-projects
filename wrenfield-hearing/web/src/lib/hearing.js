/**
 * Which speech sounds get through, for a given hearing chart.
 *
 * This is an illustration and not a test. The levels are round figures for ordinary conversation at
 * one metre, close to the "speech banana" that audiologists draw on a chart.
 */

export const PITCHES = [250, 500, 1000, 2000, 4000, 8000]
export const QUIETEST = -10
export const LOUDEST = 110

/** sound: [main pitch in hertz, level in decibels of hearing level] */
export const SOUNDS = {
  z: [280, 27], v: [260, 24], m: [300, 36], n: [340, 37], ng: [320, 39], b: [420, 36], d: [380, 34],
  j: [330, 33], w: [400, 40], l: [480, 40], ee: [320, 42], oo: [360, 44], uh: [600, 45], i: [500, 43],
  e: [640, 47], a: [800, 49], o: [760, 50], ay: [560, 46], r: [1150, 42], g: [1600, 33],
  h: [1750, 28], p: [1700, 30], ch: [2600, 37], sh: [2500, 38], k: [2900, 31], t: [4100, 28],
  x: [4600, 25], f: [4700, 21], s: [5400, 22], th: [6000, 17],
}

/** Sentences as spelling:sound pairs, so that "sh" goes missing as one sound, the way it does. */
const WRITTEN = {
  fish: 'Sh:sh e:ee _ s:s ai:e d:d _ th:th e:uh _ f:f i:i sh:sh _ sh:sh o:o p:p _ sh:sh u:uh t:t s:s _ a:a t:t _ s:s i:i x:x',
  bus: 'I:a s:z _ th:th i:i s:s _ th:th e:uh _ f:f i:i f:f t:t y:ee _ b:b u:uh s:s',
  tea: 'W:w ou:oo l:l d:d _ y:j ou:oo _ l:l i:i k:k e: _ t:t w: o:oo _ s:s u:uh g:g ar:uh s:z',
}

export const SENTENCES = Object.fromEntries(
  Object.entries(WRITTEN).map(([key, text]) => [
    key,
    text.split(' _ ').map((word) =>
      word.split(' ').map((pair) => {
        const [letters, sound] = pair.split(':')
        return { letters, sound: sound || null } // no sound: a silent letter
      }),
    ),
  ]),
)

export const plain = (words) => words.map((w) => w.map((p) => p.letters).join('')).join(' ')

/** Typical hearing at an age: ISO 7029 (2000 edition), averaged over men and women. */
const AGE_CURVE = [0.003, 0.0035, 0.004, 0.0065, 0.0125, 0.0185]
export function chartForAge(age) {
  const years = Math.max(0, age - 18)
  return AGE_CURVE.map((a) => Math.round(a * years * years))
}

/** The threshold between two measured pitches, on the chart's own (logarithmic) scale. */
export function thresholdAt(chart, hertz) {
  if (hertz <= PITCHES[0]) return chart[0]
  for (let i = 1; i < PITCHES.length; i += 1) {
    if (hertz <= PITCHES[i]) {
      const along = Math.log2(hertz / PITCHES[i - 1]) / Math.log2(PITCHES[i] / PITCHES[i - 1])
      return chart[i - 1] + along * (chart[i] - chart[i - 1])
    }
  }
  return chart.at(-1)
}

/** Background noise covers low pitches more than high ones. Levels are what it masks, by pitch. */
export const ROOMS = {
  quiet: { name: 'A quiet room', noise: [0, 0, 0, 0, 0, 0] },
  kitchen: { name: 'A kitchen with the extractor on', noise: [34, 32, 29, 25, 20, 12] },
  cafe: { name: 'A busy café', noise: [38, 40, 38, 33, 25, 16] },
}

/**
 * How far above the edge of hearing a sound arrives, in decibels. Zero or less is silence.
 * Sound drops 6 dB each time the distance doubles.
 */
export function margin(sound, chart, { distance = 1, room = 'quiet' } = {}) {
  const [hertz, level] = SOUNDS[sound]
  const arrives = level - 20 * Math.log10(distance)
  return arrives - Math.max(thresholdAt(chart, hertz), thresholdAt(ROOMS[room].noise, hertz))
}

/** Loudness as letter weight, from hairline to black. null means the sound is not heard at all. */
export function weightFor(decibels) {
  if (decibels <= 0) return null
  return Math.round(150 + Math.min(1, decibels / 32) * 700)
}

/** With two ears, each sound is heard by whichever does better. */
export function hear(words, charts, place) {
  const list = Array.isArray(charts[0]) ? charts : [charts]
  const missing = new Set()
  let total = 0
  let heard = 0
  const out = words.map((word) =>
    word.map((part) => {
      if (!part.sound) return { ...part, silent: true, weight: null }
      total += 1
      const weight = weightFor(Math.max(...list.map((chart) => margin(part.sound, chart, place))))
      if (weight === null) missing.add(part.letters.toLowerCase())
      else heard += 1
      return { ...part, weight }
    }),
  )
  // A silent letter shows if the letter before it does: we read words, not sounds.
  for (const word of out) {
    word.forEach((part, i) => {
      if (part.silent) part.weight = word[i - 1]?.weight ?? null
    })
  }
  return { words: out, total, heard, missing: [...missing] }
}

const clamp = (value) => Math.min(LOUDEST, Math.max(QUIETEST, value))

/** The chart lives after the # in the address, which browsers never send to a server. */
export function writeChart({ right, left }) {
  return `r=${right.join('.')}&l=${left.join('.')}`
}
export function readChart(hash) {
  const params = new URLSearchParams(hash.replace(/^#/, ''))
  const ear = (name) => {
    const values = (params.get(name) ?? '').split('.').map(Number)
    const whole = values.length === PITCHES.length && values.every(Number.isFinite)
    return whole ? values.map((v) => clamp(Math.round(v / 5) * 5)) : null
  }
  const right = ear('r')
  const left = ear('l')
  return right && left ? { right, left } : null
}

export const nudge = (chart, index, change) => chart.map((v, i) => (i === index ? clamp(v + change) : v))

const steps = (values) => values.map((v) => Math.round(v / 5) * 5)
export const EXAMPLES = {
  young: { name: 'Typical at 25', right: steps(chartForAge(25)), left: steps(chartForAge(25)) },
  sixty: { name: 'Typical at 60', right: steps(chartForAge(60)), left: steps(chartForAge(60)) },
  eighty: { name: 'Typical at 80', right: steps(chartForAge(80)), left: steps(chartForAge(80)) },
  noise: { name: 'Years of loud work', right: [10, 10, 10, 25, 60, 35], left: [10, 10, 15, 30, 65, 40] },
  oneside: { name: 'One ear much worse', right: [10, 10, 10, 15, 20, 25], left: [55, 60, 65, 70, 80, 85] },
}
