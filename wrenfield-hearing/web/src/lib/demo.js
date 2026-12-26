/**
 * Stands in for the API when there isn't one, so the site works as plain files. It gives the same
 * answers and the same errors, and keeps visits in this browser only.
 */
import { ApiError } from './errors.js'
import { addDays, claimsFor, daySummary, daysBetween, londonNow, options, ROOMS, serviceOf } from './diary.js'

const KEY = 'wrenfield-visits'
const HOLD_MS = 10 * 60_000
const HORIZON = 90

const read = () => {
  try {
    return JSON.parse(localStorage.getItem(KEY)) ?? []
  } catch {
    return [] // blocked or damaged storage: start afresh
  }
}
const write = (visits) => {
  try {
    localStorage.setItem(KEY, JSON.stringify(visits))
  } catch {
    throw new ApiError(0, { code: 'storage', message: 'This browser is not letting the demo save your visit.' })
  }
}

/** A diary that already has other people in it: the same for everyone on the same day. */
function others(day) {
  let seed = [...day].reduce((sum, c) => (sum * 31 + c.charCodeAt(0)) >>> 0, 7)
  const random = () => {
    seed = (Math.imul(seed ^ (seed >>> 15), 0x2c1b3c6d) + 0x9e3779b9) >>> 0
    return seed / 2 ** 32
  }
  const taken = []
  for (const code of ['check', 'wax', 'check', 'fitting', 'wax', 'check', 'tinnitus', 'check']) {
    const free = options(code, day, taken)
    if (free.length === 0) continue
    const pick = free[Math.floor(random() * free.length)]
    taken.push(...claimsFor(day, pick.start, serviceOf(code).quarters, pick.staff_id, pick.room_id))
  }
  return taken
}

const active = (v, now) => v.status === 'booked' || (v.status === 'held' && v.expires > now)
const takenOn = (day, visits, now) => [
  ...others(day),
  ...visits.filter((v) => active(v, now) && v.day === day)
    .flatMap((v) => claimsFor(v.day, v.start, v.quarters, v.staff_id, v.room_id)),
]

function earliest(day, now) {
  const { day: today, minutes } = londonNow(new Date(now + 2 * 60 * 60_000))
  if (day < today || daysBetween(today, day) > HORIZON) return null
  return day === today ? Math.ceil(minutes / 15) : 0
}

const token = (length) =>
  Array.from(crypto.getRandomValues(new Uint8Array(length)), (n) => 'ACDEFGHJKMNPQRTVWXY34679'[n % 24]).join('')

const refuse = (status, code, message) => {
  throw new ApiError(status, { code, message })
}

function choose(service, slot, visits, now) {
  const from = earliest(slot.day, now)
  if (from === null || slot.start < from) {
    refuse(422, 'not_offered', 'That time is too soon, or further ahead than the diary goes.')
  }
  const found = options(service, slot.day, takenOn(slot.day, visits, now), { staffId: slot.staff_id })
    .find((o) => o.start === slot.start)
  return found ?? refuse(409, 'slot_taken', 'That time has just gone. Please choose another.')
}

function checkGap(first, second) {
  const [low, high] = serviceOf('fitting').follow_up_days
  const gap = daysBetween(first, second)
  if (gap < low || gap > high) {
    refuse(422, 'not_offered', `The follow-up has to be ${low} to ${high} days after the fitting.`)
  }
}

function present(visit, visits) {
  const { follows, expires, room_id: roomId, key: _key, ...shown } = visit
  const second = follows ? null : visits.find((v) => v.follows === visit.ref)
  return {
    ...shown,
    room: ROOMS.find((r) => r.id === roomId).name,
    hold_expires_at: visit.status === 'held' ? new Date(expires).toISOString() : null,
    follow_up: second ? present(second, visits) : null,
  }
}

export function createDemo(clock = () => Date.now()) {
  const find = (visits, ref, code) =>
    visits.find((v) => v.ref === ref.toUpperCase() && v.code === code.toUpperCase()) ??
    refuse(404, 'not_found', "We can't find a visit with that reference and code.")
  const together = (visit) => (v) => v.ref === visit.ref || v.follows === visit.ref

  return {
    async availability({ service, from, days, staffId }) {
      const visits = read()
      return Array.from({ length: days }, (_, i) => {
        const day = addDays(from, i)
        const first = earliest(day, clock())
        const free = first === null ? [] : options(service, day, takenOn(day, visits, clock()), { staffId, earliest: first })
        return { day, times: daySummary(free) }
      })
    },
    async hold({ service, day, start, staff_id: staffId, follow_up: followUp }, key) {
      const visits = read()
      const before = visits.find((v) => v.key === key)
      if (before) return present(before, visits)
      const place = (code, slot, extra) => {
        const { staff_id, room_id } = choose(code, slot, visits, clock())
        const visit = {
          ref: `WH${token(6)}`, code: token(8), service: code, day: slot.day, start: slot.start,
          quarters: serviceOf(code).quarters, staff_id, room_id, status: 'held', expires: clock() + HOLD_MS, name: null, ...extra,
        }
        visits.push(visit)
        return visit
      }
      if (followUp) checkGap(day, followUp.day)
      const first = place(service, { day, start, staff_id: staffId }, { key })
      if (followUp) place('review', { ...followUp, staff_id: first.staff_id }, { follows: first.ref })
      write(visits)
      return present(first, visits)
    },
    async confirm(ref, code, details) {
      const visits = read()
      const visit = find(visits, ref, code)
      if (visit.status !== 'booked') {
        if (!active(visit, clock())) {
          refuse(410, 'hold_expired', 'We kept that time for you as long as we could. Please choose again.')
        }
        // The demo keeps a name to show and nothing else.
        visits.filter(together(visit)).forEach((v) => Object.assign(v, { status: 'booked', name: details.name }))
        write(visits)
      }
      return present(visit, visits)
    },
    async get(ref, code) {
      const visits = read()
      return present(find(visits, ref, code), visits)
    },
    async move(ref, code, slot) {
      const visits = read()
      const visit = find(visits, ref, code)
      const second = visits.find((v) => v.follows === visit.ref)
      if (visit.follows) checkGap(visits.find((v) => v.ref === visit.follows).day, slot.day)
      if (second) checkGap(slot.day, second.day)
      const paired = Boolean(visit.follows ?? second)
      const rest = visits.filter((v) => v !== visit)
      const chosen = choose(visit.service, { ...slot, staff_id: paired ? visit.staff_id : slot.staff_id }, rest, clock())
      Object.assign(visit, { day: slot.day, ...chosen })
      write(visits)
      return present(visit, visits)
    },
    async cancel(ref, code) {
      const visits = read()
      const visit = find(visits, ref, code)
      visits.filter(together(visit)).forEach((v) => Object.assign(v, { status: 'cancelled', name: null }))
      write(visits)
      return present(visit, visits)
    },
  }
}
