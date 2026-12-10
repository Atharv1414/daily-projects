import { vi } from 'vitest'
import recorded from '../../contract/examples.json'

export const contract = recorded

const WHO = {
  [contract.cards.member]: contract.me,
  [contract.cards.new]: contract.new_me,
  [contract.cards.librarian]: contract.librarian_me,
}

/** Answers like the API, from responses recorded from the API. Shared with the browser tests. */
export function answer(path, { method = 'GET', body, card } = {}) {
  const no = (status, code, message) => [status, { error: { code, message, details: [] } }]
  const isPath = path.split('?')[0]
  if (contract.examples[isPath]) return [200, contract.examples[isPath]]
  const who = WHO[card]
  if (!who) return no(isPath.startsWith('/varieties') ? 404 : 401, 'unauthorised', 'We do not recognise that card number.')
  if (isPath === '/me') return [200, who]
  if (isPath === '/desk/waiting') return [200, contract.waiting]
  if (method === 'POST' && isPath === '/loans') {
    const recordedLoan = body.varieties.length > who.allowance.left ? contract.over_allowance : contract.loan
    return [recordedLoan.status, recordedLoan.response]
  }
  if (method === 'POST' && isPath.endsWith('/returns')) {
    const found = body.nearest_m === null ? contract.return_true : contract.return_crossed
    return [found.status, found.response]
  }
  if (method === 'POST' && isPath.startsWith('/batches/')) return [200, {}]
  return no(404, 'not_found', `not recorded: ${path}`)
}

/** Replaces fetch. `override(path, options)` may return its own [status, body] or throw. */
export function mockApi(override = () => undefined) {
  const spy = vi.fn(async (url, init = {}) => {
    const path = String(url).replace(/^\/api/, '')
    const options = {
      method: init.method,
      body: init.body ? JSON.parse(init.body) : undefined,
      card: init.headers?.authorization?.replace('Bearer ', ''),
      key: init.headers?.['idempotency-key'],
    }
    const [status, body] = override(path, options) ?? answer(path, options)
    return { ok: status < 400, status, json: async () => body }
  })
  vi.stubGlobal('fetch', spy)
  return spy
}
