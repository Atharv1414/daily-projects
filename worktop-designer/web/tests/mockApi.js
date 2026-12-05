import { vi } from 'vitest'
import recorded from '../../contract/contract.json'

export const contract = recorded

/** Replaces fetch with a replay of the recorded API responses. Returns the spy. */
export function mockApi({ fail = false, bookingStatus } = {}) {
  const spy = vi.fn(async (url, init = {}) => {
    const path = decodeURIComponent(String(url).replace(/^\/api/, ''))
    const respond = (status, body) => ({ ok: status < 400, status, json: async () => body })
    if (fail) throw new TypeError('network down')
    const method = init.method ?? 'GET'
    if (method === 'POST' && path === '/quotes') return respond(201, contract.create.response)
    if (method === 'PUT') return respond(409, contract.stale.response)
    if (method === 'POST' && path.endsWith('/booking')) {
      if (bookingStatus === 409) return respond(409, contract.week_full.response)
      return respond(201, contract.booking.response)
    }
    if (path === `/quotes/${contract.new_ref}`) return respond(200, contract.create.response)
    const body = contract.examples[path]
    return body === undefined ? respond(404, { error: { code: 'not_found', message: `no quote ${path}` } }) : respond(200, body)
  })
  vi.stubGlobal('fetch', spy)
  return spy
}
