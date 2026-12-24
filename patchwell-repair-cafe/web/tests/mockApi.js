import { vi } from 'vitest'
import contract from '../../contract/examples.json'
import { makeAnswer } from './answer.js'

export { contract }

/** Replaces fetch. `override(path, options)` may return its own [status, body], or throw. */
export function mockApi(override = () => undefined) {
  const answer = makeAnswer(contract)
  const spy = vi.fn(async (url, init = {}) => {
    const path = String(url).replace(/^\/api/, '')
    const options = { method: init.method, headers: init.headers, body: init.body ? JSON.parse(init.body) : undefined }
    const [status, body] = override(path, options) ?? answer(path, options)
    return { ok: status < 400, status, json: async () => structuredClone(body) }
  })
  vi.stubGlobal('fetch', spy)
  return spy
}
