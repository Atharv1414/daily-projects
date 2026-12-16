import { longestFloat, resolveMotif } from './motifs.js'
import { BALL, lightness, shade } from './yarn.js'

/** Finished measurements in centimetres. */
export const SIZES = [
  { id: 1, chest: 86, body: 36, sleeve: 43, upperArm: 31, wrist: 20, depth: 21, neck: 42 },
  { id: 2, chest: 92, body: 37, sleeve: 44, upperArm: 33, wrist: 20, depth: 22, neck: 43 },
  { id: 3, chest: 98, body: 38, sleeve: 45, upperArm: 35, wrist: 21, depth: 23, neck: 44 },
  { id: 4, chest: 104, body: 39, sleeve: 46, upperArm: 37, wrist: 22, depth: 24, neck: 45 },
  { id: 5, chest: 112, body: 40, sleeve: 46, upperArm: 40, wrist: 23, depth: 25, neck: 46 },
  { id: 6, chest: 120, body: 41, sleeve: 47, upperArm: 43, wrist: 24, depth: 26, neck: 47 },
  { id: 7, chest: 130, body: 42, sleeve: 47, upperArm: 47, wrist: 25, depth: 27, neck: 48 },
  { id: 8, chest: 140, body: 42, sleeve: 47, upperArm: 50, wrist: 26, depth: 28, neck: 49 },
]

export const TENSION = { minStitches: 18, maxStitches: 36, minRounds: 20, maxRounds: 48 }
export const MAX_BANDS = 8

/** Plain rounds between bands. The first of them is the decrease round. */
const GAP = 2
const UNDERARM_CM = 8
const FLOAT_CM = 2.5
const SPARE = 1.1

export const size = (id) => SIZES.find((s) => s.id === id)

const even = (n) => Math.round(n / 2) * 2

/** Stitches on the needle where body and sleeves join, and at the neck. */
export function castOff(design) {
  const s = size(design.size)
  const perCm = design.stitches / 10
  return {
    base: even((s.chest + 2 * s.upperArm - 4 * UNDERARM_CM) * perCm),
    neck: even(s.neck * perCm),
    rounds: Math.round((s.depth * design.rounds) / 10),
  }
}

/** Spreads decreases evenly and says it the way a pattern would. */
export function decreaseRound(from, to) {
  const count = from - to
  if (count === 0) return 'Knit, no decreases.'
  const group = Math.floor(from / count)
  const longer = from % count
  const step = (n) => (n > 2 ? `k${n - 2}, k2tog` : 'k2tog')
  if (group < 2) return `Decrease ${count} stitches over two rounds.`
  if (longer === 0) return `(${step(group)}) ${count} times.`
  return `(${step(group)}) ${count - longer} times, (${step(group + 1)}) ${longer} times.`
}

/** Takes the plain rounds above the last band down to the neck, losing at most a fifth at a time. */
export function finishNeck(from, neck, used, free) {
  if (from <= neck || free === 0) return []
  const count = Math.min(free, Math.ceil(Math.log(neck / from) / Math.log(0.8)))
  const ratio = (neck / from) ** (1 / count)
  const steps = []
  let now = from
  for (let i = 1; i <= count; i += 1) {
    const to = i === count ? neck : Math.round(from * ratio ** i)
    steps.push({ round: used + Math.floor(((i - 0.5) * free) / count) + 1, from: now, to, instruction: decreaseRound(now, to) })
    now = to
  }
  return steps
}

/**
 * Works out the whole yoke from the chest up. Bands are placed in order and each gets the number of
 * stitches nearest to the shaping line that its motif divides into exactly, so no repeat is cut.
 */
export function planYoke(design) {
  const { base, neck, rounds } = castOff(design)
  const line = (round) => {
    // Knit straight over the shoulders for the first fifth, then narrow steadily to the neck.
    const t = Math.min(1, Math.max(0, (round / rounds - 0.2) / 0.8))
    return base - (base - neck) * t
  }

  const perRound = []
  const bands = []
  let stitches = base
  let at = GAP
  for (let i = 0; i < GAP; i += 1) perRound.push({ stitches, colour: design.main })

  design.bands.forEach((band, index) => {
    const m = resolveMotif(band.motif)
    const target = line(at + m.height / 2)
    const most = Math.floor(stitches / m.width)
    const repeats = Math.max(1, Math.min(most, Math.round(target / m.width)))
    const next = repeats * m.width
    const fits = at + m.height <= rounds
    const last = perRound[perRound.length - 1]
    last.decrease = stitches - next
    last.stitches = next
    bands.push({
      index, motif: m, start: at + 1, end: at + m.height, repeats, stitches: next, fits,
      from: stitches, decrease: stitches - next, instruction: decreaseRound(stitches, next),
    })
    stitches = next
    for (let y = m.height - 1; y >= 0; y -= 1) {
      const row = m.rows[y]
      const middle = Math.abs(y - (m.height - 1) / 2) <= m.height / 6
      perRound.push({ stitches, colour: band.ground, pattern: middle ? band.centre : band.colour, row, band: index })
    }
    for (let i = 0; i < GAP; i += 1) perRound.push({ stitches, colour: band.ground })
    at += m.height + GAP
  })

  const used = perRound.length
  while (perRound.length < rounds) perRound.push({ stitches, colour: design.main })
  const kept = perRound.slice(0, rounds)
  const free = Math.max(0, rounds - used)
  const finish = finishNeck(stitches, neck, used, free)
  for (const step of finish) {
    for (let i = step.round - 1; i < rounds; i += 1) kept[i].stitches = step.to
    kept[step.round - 1].decrease = step.from - step.to
  }
  return {
    base, neck, rounds, used: Math.min(used, rounds), free, bands, perRound: kept, finish, top: stitches,
    total: kept.reduce((sum, r) => sum + r.stitches, 0),
  }
}

/** Anything that would annoy the knitter, worst first. */
export function checkYoke(design, plan) {
  const found = []
  const tooTall = plan.bands.filter((b) => !b.fits)
  if (tooTall.length) {
    const over = plan.bands.at(-1).end - plan.rounds
    found.push({ level: 'stop', id: 'height', band: tooTall[0].index,
      text: `The bands are ${over} ${over === 1 ? 'round' : 'rounds'} taller than the yoke. Take one out, or choose a shorter motif.` })
  }
  if (!tooTall.length && plan.top > plan.neck && plan.finish.length < Math.ceil(Math.log(plan.neck / plan.top) / Math.log(0.8))) {
    found.push({ level: 'stop', id: 'neck', band: plan.bands.length - 1,
      text: `There is no room left above the top band to narrow ${plan.top} stitches to ${plan.neck} for the neck. Leave some plain rounds at the top.` })
  }
  const longest = Math.floor((FLOAT_CM * design.stitches) / 10)
  plan.bands.forEach((b) => {
    const name = `Band ${b.index + 1} (${b.motif.name})`
    if (b.decrease > b.from / 3) {
      found.push({ level: 'stop', id: 'steep', band: b.index, text: `${name} loses ${b.decrease} of ${b.from} stitches in one round, which will pucker. Swap it with a lower band.` })
    }
    const rows = b.motif.rows.filter((r) => longestFloat(r) > longest).length
    if (rows) {
      found.push({ level: 'note', id: 'float', band: b.index,
        text: `${name} carries yarn behind more than ${longest} stitches in ${rows} ${rows === 1 ? 'round' : 'rounds'}. Catch the strand halfway.` })
    }
    const { ground, colour, centre } = design.bands[b.index]
    const close = [...new Set([colour, centre])].filter((c) => Math.abs(lightness(shade(c).hex) - lightness(shade(ground).hex)) < 14)
    if (close.length) {
      found.push({ level: 'note', id: 'contrast', band: b.index,
        text: `${close.map((c) => shade(c).name).join(' and ')} on ${shade(ground).name} will be hard to see in ${name.toLowerCase()}. Pick a lighter or darker shade.` })
    }
  })
  return found.sort((a, b) => (a.level === b.level ? a.band - b.band : a.level === 'stop' ? -1 : 1))
}

/** Metres of each shade for the whole jumper, then balls with a tenth to spare. */
export function yarnNeeded(design, plan) {
  const s = size(design.size)
  const width = 10 / design.stitches
  // A knitted loop uses about four times its own width in yarn; a strand behind uses one width.
  const loop = (4.1 * width) / 100
  const strand = (1.1 * width) / 100
  const metres = new Map()
  const add = (id, m) => metres.set(id, (metres.get(id) ?? 0) + m)

  const perCm = (design.stitches / 10) * (design.rounds / 10)
  const plainArea = s.chest * s.body + 2 * s.sleeve * ((s.upperArm + s.wrist) / 2)
  add(design.main, plainArea * perCm * loop)
  plan.perRound.forEach((r) => {
    const inPattern = r.row ? [...r.row].filter((c) => c === '#').length / r.row.length : 0
    const carried = inPattern > 0 && inPattern < 1
    add(r.colour, r.stitches * ((1 - inPattern) * loop + (carried ? inPattern * strand : 0)))
    if (inPattern > 0) add(r.pattern, r.stitches * (inPattern * loop + (carried ? (1 - inPattern) * strand : 0)))
  })
  return [...metres]
    .map(([id, m]) => ({ id, metres: Math.ceil(m), balls: Math.ceil((m * SPARE) / BALL.metres) }))
    .filter((line) => line.metres > 0)
    .sort((a, b) => b.metres - a.metres)
}
