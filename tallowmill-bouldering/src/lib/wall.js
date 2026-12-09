/**
 * The bouldering wall at Tallowmill: four sections, six colour circuits, and the problems on them.
 * Everything is generated from a fixed seed so the site, the tests and the screenshots agree.
 * Coordinates are in the wall drawing's own units (viewBox 0 0 1200 520).
 */

/** Small, fast, seedable PRNG (mulberry32). */
export function rng(seed) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** Stable 32-bit hash of a string (FNV-1a), for anything that must not change between visits. */
export function hash(text) {
  let h = 0x811c9dc5
  for (let i = 0; i < text.length; i += 1) {
    h ^= text.charCodeAt(i)
    h = Math.imul(h, 0x01000193)
  }
  return h >>> 0
}

export const SECTIONS = [
  { id: 'slab', name: 'The Slab', angle: 80, code: 'SL', x0: 20, x1: 270, reset: '2026-11-30', blurb: 'Less than vertical. Feet, balance and trusting small edges.' },
  { id: 'wave', name: 'The Wave', angle: 100, code: 'WV', x0: 280, x1: 570, reset: '2026-12-07', blurb: 'A gently rolling wall, slightly overhanging, good for warming up and for volumes.' },
  { id: 'cave', name: 'The Cave', angle: 135, code: 'CV', x0: 580, x1: 900, reset: '2026-11-23', blurb: 'Steep and powerful. Under the old tallow vats, where the roof dips to 3.4 metres.' },
  { id: 'prow', name: 'The Prow', angle: 115, code: 'PR', x0: 910, x1: 1180, reset: '2026-12-07', blurb: 'An arête that sticks out into the room. Compression, heel hooks and big moves.' },
]

/** Circuits in order of difficulty. Font grades, the scale used on most UK walls. */
export const CIRCUITS = [
  { id: 'yellow', name: 'Yellow', grades: ['3', '4'], colour: '#f2c230', ink: '#3b2f00' },
  { id: 'green', name: 'Green', grades: ['4+', '5'], colour: '#3fa34d', ink: '#06250c' },
  { id: 'blue', name: 'Blue', grades: ['5+', '6A'], colour: '#2f74d0', ink: '#001a3d' },
  { id: 'purple', name: 'Purple', grades: ['6A+', '6B', '6B+'], colour: '#8a4fbf', ink: '#1e0533' },
  { id: 'red', name: 'Red', grades: ['6C', '6C+', '7A'], colour: '#d6403a', ink: '#330200' },
  { id: 'black', name: 'Black', grades: ['7A+', '7B', '7B+'], colour: '#23272b', ink: '#ffffff' },
]

export const GRADES = CIRCUITS.flatMap((c) => c.grades)

const STYLES = ['crimps', 'slopers', 'pinches', 'compression', 'dyno', 'heel hooks', 'toe hooks', 'mantle', 'volumes', 'balance']
const SETTERS = ['Priya', 'Tom', 'Ffion', 'Kwame', 'Ana', 'Hollie']
const NAMES = [
  'Wick and Wax', 'Candle in the Wind', 'Tallow Story', 'The Chandler', 'Rendered Down', 'Snuffer',
  'Beeswax Bypass', 'Mould Line', 'Drip Feed', 'Wicked', 'Long Burn', 'Night Shift', 'Hot Pour',
  'Mill Race', 'Sluice Gate', 'The Vats', 'Grease Monkey', 'Soft Wax', 'Taper', 'Flicker',
  'Ember', 'Smoke Signal', 'Lantern', 'Gutter', 'The Dipping Room', 'Spill', 'Pure Stearin',
  'Pilot Light', 'Last Light', 'Waxing Moon', 'Wane', 'Spermaceti', 'Paraffin Dreams', 'Chimney',
  'Bell Jar', 'Votive', 'Rushlight', 'Lamp Black', 'Stub', 'Melt', 'Hearth', 'Firebox', 'Stack',
  'Overtime', 'Payday', 'The Foreman', 'Clocking Off', 'Tea Break',
]

/** Problems per section, per circuit (index matches CIRCUITS). */
const MIX = {
  slab: [2, 3, 3, 2, 1, 0],
  wave: [3, 3, 3, 3, 2, 1],
  cave: [0, 2, 3, 3, 3, 2],
  prow: [1, 2, 2, 3, 2, 2],
}

function buildProblems() {
  const random = rng(20261207)
  const problems = []
  let n = 0
  for (const section of SECTIONS) {
    let number = 1
    MIX[section.id].forEach((count, ci) => {
      const circuit = CIRCUITS[ci]
      for (let k = 0; k < count; k += 1) {
        const width = section.x1 - section.x0
        const holdCount = 5 + Math.floor(random() * 4) + Math.min(ci, 2)
        let x = section.x0 + 30 + random() * (width - 60)
        const holds = []
        for (let h = 0; h < holdCount; h += 1) {
          const y = 470 - (h * 400) / (holdCount - 1) + (random() - 0.5) * 18
          x = Math.min(section.x1 - 22, Math.max(section.x0 + 22, x + (random() - 0.5) * (60 + ci * 12)))
          holds.push({ x: Math.round(x), y: Math.round(y), r: Math.round(8 + random() * (ci < 3 ? 9 : 6)), turn: Math.round(random() * 180) })
        }
        const grade = circuit.grades[Math.floor(random() * circuit.grades.length)]
        const style = [STYLES[Math.floor(random() * STYLES.length)], STYLES[Math.floor(random() * STYLES.length)]]
        const id = `${section.code}-${String(number).padStart(2, '0')}`
        problems.push({
          id,
          name: NAMES[n % NAMES.length],
          section: section.id,
          circuit: circuit.id,
          grade,
          setter: SETTERS[Math.floor(random() * SETTERS.length)],
          set: section.reset,
          styles: [...new Set(style)],
          holds,
          // Two start holds for most problems (hands matched or split); the last hold is the top.
          starts: ci < 4 ? 2 : 1,
        })
        number += 1
        n += 1
      }
    })
  }
  return problems
}

export const PROBLEMS = buildProblems()

export const sectionById = (id) => SECTIONS.find((s) => s.id === id)
export const circuitById = (id) => CIRCUITS.find((c) => c.id === id)
export const problemById = (id) => PROBLEMS.find((p) => p.id === id)

/** Index on the grade scale; higher is harder. -1 for unknown grades. */
export const gradeRank = (grade) => GRADES.indexOf(grade)

/** The latest reset date across the wall: problems set on it are "new". */
export const LATEST_RESET = SECTIONS.map((s) => s.reset).sort().at(-1)

export const isNew = (problem) => problem.set === LATEST_RESET

/**
 * Filters problems. All criteria are optional; unknown values are ignored rather than emptying
 * the list, so a mistyped link still shows something.
 */
export function filterProblems(problems, { section, circuit, style, fresh, q } = {}) {
  const term = (q ?? '').trim().toLowerCase()
  return problems.filter(
    (p) =>
      (!section || !sectionById(section) || p.section === section) &&
      (!circuit || !circuitById(circuit) || p.circuit === circuit) &&
      (!style || p.styles.includes(style)) &&
      (!fresh || isNew(p)) &&
      (!term || p.name.toLowerCase().includes(term) || p.id.toLowerCase() === term || p.setter.toLowerCase().includes(term)),
  )
}

/** How many problems each circuit has, for the chip counts. */
export function circuitCounts(problems) {
  const counts = Object.fromEntries(CIRCUITS.map((c) => [c.id, 0]))
  for (const p of problems) counts[p.circuit] += 1
  return counts
}

export const ALL_STYLES = STYLES
