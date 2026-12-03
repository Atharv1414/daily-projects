import { vi } from 'vitest'
import recorded from '../../contract/examples.json'

export const contract = recorded

/** Replaces fetch with a replay of the recorded API responses. Returns the spy. */
export function mockApi({ fail = false } = {}) {
  const spy = vi.fn(async (url, init = {}) => {
    const path = decodeURIComponent(String(url).replace(/^\/api/, ''))
    const respond = (status, body) => ({ ok: status < 400, status, json: async () => body })
    if (fail) throw new TypeError('network down')
    const auth = init.headers?.authorization
    if (path === '/whoami') {
      if (auth === `Bearer ${contract.tokens.volunteer}`) return respond(200, { role: 'volunteer' })
      if (auth === `Bearer ${contract.tokens.coordinator}`) return respond(200, { role: 'coordinator' })
      return respond(401, { error: { code: 'unauthorised', message: 'that token is not recognised' } })
    }
    if (init.method === 'POST') {
      const body = JSON.parse(init.body ?? '{}')
      if (path === '/parcels/plan') {
        return body.voucher === contract.needs_review.request.voucher && !body.override_review
          ? respond(409, contract.needs_review.response)
          : respond(200, contract.plan.response)
      }
      if (path === '/parcels') return respond(201, contract.pack.response)
      if (path === '/donations') return respond(201, contract.donation.response)
      if (path.endsWith('/collect')) return respond(200, { ...contract.pack.response, status: 'collected' })
    }
    const body = contract.examples[path]
    return body === undefined ? respond(404, { error: { code: 'not_found', message: path } }) : respond(200, body)
  })
  vi.stubGlobal('fetch', spy)
  return spy
}
