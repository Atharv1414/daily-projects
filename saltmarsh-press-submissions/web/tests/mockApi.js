import { vi } from 'vitest'
import recorded from '../../contract/examples.json'
import { makeAnswer } from './answer.js'

export const contract = recorded
export const answer = makeAnswer(contract)

/** Replaces fetch. `override(path, options)` may return its own [status, body]. */
export function mockApi(override = () => undefined) {
  const spy = vi.fn(async (url, init = {}) => {
    const path = String(url).replace(/^\/api/, '')
    const options = {
      method: init.method,
      body: init.body ? JSON.parse(init.body) : undefined,
      token: init.headers?.authorization?.replace('Bearer ', ''),
      key: init.headers?.['idempotency-key'],
    }
    const [status, body] = override(path, options) ?? answer(path, options)
    return { ok: status < 400, status, json: async () => body }
  })
  vi.stubGlobal('fetch', spy)
  return spy
}
