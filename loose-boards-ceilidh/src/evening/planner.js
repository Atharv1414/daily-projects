/** Building an evening: which dances, in what order, for these people in that hall. */
import { DANCES, findDance } from '../dance/dances.js'
import { footprint, perform } from '../dance/perform.js'

export const GAP_MINUTES = 3
export const BREAK_MINUTES = 25
/** Anything this long gets a break half way. */
export const BREAK_FROM = 90

export const MOODS = {
  gentle: { label: 'Gentle', curve: [2, 3, 3, 3] },
  mixed: { label: 'A bit of everything', curve: [2, 3, 4, 5] },
  lively: { label: 'Lively', curve: [3, 4, 4, 5] },
}

/** Floor for one person in a dance with no sets, in square metres. */
const ELBOW_ROOM = 2.5

/**
 * How many people one dance puts on the floor at once. Sets are tried both ways round. A dance for
 * couples round the room has no sets, so there it is a question of how much floor there is.
 */
export function room(dance, hall) {
  if (dance.open) {
    const people = 2 * Math.floor((hall.width * hall.length) / ELBOW_ROOM / 2)
    return { sets: people >= 12 ? 1 : 0, people: people >= 12 ? people : 0 }
  }
  const { width, height } = footprint(dance)
  const fit = (w, h) => Math.floor(hall.width / w) * Math.floor(hall.length / h)
  const sets = Math.max(fit(width, height), fit(height, width))
  return { sets, people: sets * perform(dance).ids.length }
}

export function hasBreak(list) {
  return list.reduce((sum, d) => sum + d.minutes + GAP_MINUTES, -GAP_MINUTES) >= BREAK_FROM - BREAK_MINUTES && list.length >= 4
}

/** The running order with clock offsets in minutes. The break goes after the first half. */
export function schedule(ids) {
  const list = ids.map(findDance).filter(Boolean)
  const breakAfter = hasBreak(list) ? Math.ceil(list.length / 2) - 1 : -1
  const items = []
  let minute = 0
  list.forEach((dance, i) => {
    items.push({ kind: 'dance', dance, from: minute, to: minute + dance.minutes })
    minute += dance.minutes
    if (i === breakAfter) {
      items.push({ kind: 'break', from: minute, to: minute + BREAK_MINUTES })
      minute += BREAK_MINUTES
    } else if (i < list.length - 1) {
      minute += GAP_MINUTES
    }
  })
  return { items, minutes: minute }
}

function wanted(curve, position) {
  const x = position * (curve.length - 1)
  const i = Math.min(curve.length - 2, Math.floor(x))
  return curve[i] + (curve[i + 1] - curve[i]) * (x - i)
}

/** Lower is better. Each term is a thing callers say to each other after a bad night. */
export function cost(ids, { minutes, guests, hall, mood }) {
  const list = ids.map(findDance)
  if (list.length === 0) return Infinity
  const used = schedule(ids).minutes
  if (used > minutes) return Infinity
  const { curve } = MOODS[mood]
  let sum = (minutes - used) * 0.2
  sum += (5 - list[0].ease) * 1.5
  list.forEach((dance, i) => {
    const target = wanted(curve, list.length === 1 ? 0 : i / (list.length - 1))
    sum += (dance.energy - target) ** 2 * 0.8
    if (i > 0 && dance.shape === list[i - 1].shape) sum += 4
    const share = Math.min(1, room(dance, hall).people / guests)
    sum += share === 0 ? 50 : (1 - share) * 2.5 + (share < 1 / 3 ? 2 : 0)
  })
  return sum
}

/** Tries every order of every choice of dances. With seven that is 13,699, which takes no time. */
export function suggest(options) {
  let best = { ids: [], cost: Infinity }
  const visit = (chosen) => {
    if (chosen.length > 0) {
      const c = cost(chosen, options)
      if (c === Infinity) return // Already too long, so adding more cannot help.
      if (c < best.cost) best = { ids: [...chosen], cost: c }
    }
    for (const { id } of DANCES) {
      if (!chosen.includes(id)) visit([...chosen, id])
    }
  }
  visit([])
  return best.ids
}

/** Things worth changing, in the order they matter. */
export function advice(ids, { minutes, guests, hall }) {
  const list = ids.map(findDance).filter(Boolean)
  const notes = []
  if (list.length === 0) return notes
  const over = schedule(ids).minutes - minutes
  if (over > 0) notes.push(`This runs ${over} minutes over. Take one out, or book us for longer.`)
  if (over <= -45) notes.push(`There are ${-over} minutes left over. We can run a favourite twice, or play while people dance as they like.`)
  for (const dance of list) {
    if (room(dance, hall).sets === 0) {
      const { width, height } = footprint(dance)
      notes.push(`${dance.name} needs ${width.toFixed(1)} by ${height.toFixed(1)} metres of clear floor. This hall is too small for it.`)
    }
  }
  const tight = list.filter((d) => room(d, hall).sets > 0 && room(d, hall).people < guests / 3)
  if (tight.length > 0) {
    notes.push(`${tight.map((d) => d.name).join(' and ')} would leave more than two thirds of your guests watching. We can run ${tight.length > 1 ? 'them' : 'it'} twice.`)
  }
  if (list[0].ease < 4) notes.push(`${list[0].name} is a hard one to start with. Begin with something easier and people will stay on the floor.`)
  list.slice(1).forEach((dance, i) => {
    if (dance.shape === list[i].shape) notes.push(`${list[i].name} and ${dance.name} use the same shape. Put something between them.`)
  })
  for (let i = 2; i < list.length; i++) {
    if (list[i].energy + list[i - 1].energy + list[i - 2].energy >= 13) {
      notes.push(`${list[i - 2].name}, ${list[i - 1].name} and ${list[i].name} are a lot in a row. Somebody will need a sit-down.`)
    }
  }
  return notes
}

// ---- The address bar ----

export const DEFAULTS = { minutes: 120, guests: 70, width: 10, length: 16, mood: 'mixed' }

const LIMITS = { minutes: [30, 180], guests: [8, 300], width: [4, 30], length: [4, 40] }

/** Reads a plan from the address. Anything missing or silly falls back to something sensible. */
export function readPlan(search) {
  const params = new URLSearchParams(search)
  const number = (key) => {
    const value = Number(params.get(key))
    const [low, high] = LIMITS[key]
    return params.has(key) && Number.isFinite(value) ? Math.min(high, Math.max(low, Math.round(value))) : DEFAULTS[key]
  }
  const mood = Object.hasOwn(MOODS, params.get('mood') ?? '') ? params.get('mood') : DEFAULTS.mood
  const plan = { minutes: number('minutes'), guests: number('guests'), width: number('width'), length: number('length'), mood }
  const ids = params.has('dances')
    ? [...new Set((params.get('dances') ?? '').split('.'))].filter((id) => findDance(id))
    : null
  return { ...plan, ids }
}

export function writePlan({ minutes, guests, width, length, mood, ids }) {
  const params = new URLSearchParams({ minutes, guests, width, length, mood })
  if (ids) params.set('dances', ids.join('.'))
  return params.toString()
}

export const optionsOf = (plan) => ({
  minutes: plan.minutes,
  guests: plan.guests,
  mood: plan.mood,
  hall: { width: plan.width, length: plan.length },
})
