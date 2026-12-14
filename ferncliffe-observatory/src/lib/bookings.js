// Demo bookings live in this browser only (localStorage). Nothing is sent anywhere.

const KEY = 'ferncliffe.bookings.v1'

export function loadBookings(storage = globalThis.localStorage) {
  try {
    const raw = storage?.getItem(KEY)
    const list = raw ? JSON.parse(raw) : []
    return Array.isArray(list) ? list.filter((b) => b && typeof b.ref === 'string' && typeof b.session === 'string') : []
  } catch {
    return []
  }
}

export function saveBooking(booking, storage = globalThis.localStorage) {
  const list = loadBookings(storage).filter((b) => b.ref !== booking.ref)
  list.push(booking)
  storage?.setItem(KEY, JSON.stringify(list))
  return list
}

export function cancelBooking(ref, storage = globalThis.localStorage) {
  const list = loadBookings(storage).filter((b) => b.ref !== ref)
  storage?.setItem(KEY, JSON.stringify(list))
  return list
}

export const bookedFor = (session, list) => list.filter((b) => b.session === session).reduce((n, b) => n + b.people, 0)
