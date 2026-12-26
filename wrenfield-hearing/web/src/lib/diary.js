/** The clinic's free-time rules, as in the API (diary.py). Both are tested against contract.json. */
import contract from '../../../contract/contract.json'

export const { services: SERVICES, staff: STAFF, rooms: ROOMS, closed: CLOSED } = contract.clinic
export const serviceOf = (code) => SERVICES.find((s) => s.code === code)
export const staffOf = (id) => STAFF.find((s) => s.id === id)

export const clock = (quarter) =>
  `${String(Math.floor(quarter / 4)).padStart(2, '0')}:${String((quarter % 4) * 15).padStart(2, '0')}`

/** Dates are plain YYYY-MM-DD text, handled in UTC so that no time zone can shift them. */
const utc = (day) => new Date(`${day}T00:00:00Z`)
export const addDays = (day, n) => new Date(utc(day).getTime() + n * 86_400_000).toISOString().slice(0, 10)
export const daysBetween = (a, b) => Math.round((utc(b) - utc(a)) / 86_400_000)
export const weekday = (day) => (utc(day).getUTCDay() + 6) % 7 // Monday is 0
export const longDate = (day) =>
  utc(day).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })
export const shortDate = (day) => ({
  name: utc(day).toLocaleDateString('en-GB', { weekday: 'short', timeZone: 'UTC' }),
  number: utc(day).getUTCDate(),
  month: utc(day).toLocaleDateString('en-GB', { month: 'short', timeZone: 'UTC' }),
})

/** What the clock says in London, whatever the visitor's own time zone. */
export function londonNow(now = new Date()) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    }).formatToParts(now).map((p) => [p.type, p.value]),
  )
  return { day: `${parts.year}-${parts.month}-${parts.day}`, minutes: Number(parts.hour) * 60 + Number(parts.minute) }
}

export function options(serviceCode, day, taken, { staffId = null, earliest = 0 } = {}) {
  if (CLOSED.includes(day)) return []
  const service = serviceOf(serviceCode)
  const used = new Set(taken.filter((c) => c[1] === day).map((c) => `${c[0]}/${c[2]}`))
  const load = Object.fromEntries(
    STAFF.map((s) => [s.id, [...used].filter((u) => u.startsWith(`s${s.id}/`)).length]),
  )
  const rooms = service.room_kinds.flatMap((kind) => ROOMS.filter((r) => r.kind === kind))
  const found = []
  for (const person of STAFF) {
    const hours = person.rota[weekday(day)]
    if (!hours || !person.skills.includes(service.skill) || (staffId && person.id !== staffId)) continue
    for (let start = Math.max(hours[0], earliest); start + service.quarters <= hours[1]; start += 1) {
      const span = Array.from({ length: service.quarters }, (_, i) => start + i)
      const free = (resource) => span.every((q) => !used.has(`${resource}/${q}`))
      if (start < person.lunch[1] && person.lunch[0] < start + service.quarters) continue
      if (!free(`s${person.id}`)) continue
      const room = rooms.find((r) => free(`r${r.id}`))
      if (room) found.push({ start, staff_id: person.id, room_id: room.id })
    }
  }
  return found.sort((a, b) => a.start - b.start || load[a.staff_id] - load[b.staff_id] || a.staff_id - b.staff_id)
}

export function daySummary(choices) {
  const byStart = new Map()
  for (const c of choices) byStart.set(c.start, [...(byStart.get(c.start) ?? []), c.staff_id])
  return [...byStart].map(([start, staff]) => ({ start, staff: staff.toSorted((a, b) => a - b) }))
}

export const claimsFor = (day, start, quarters, staffId, roomId) =>
  [`r${roomId}`, `s${staffId}`].flatMap((resource) =>
    Array.from({ length: quarters }, (_, i) => [resource, day, start + i]),
  )
