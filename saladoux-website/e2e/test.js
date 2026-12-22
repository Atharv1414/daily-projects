import { spawn } from 'node:child_process'
import { test as base } from '@playwright/test'

/** Gives each worker its own server and empty database, so tests run side by side without taking each other's collection times. */
export const test = base.extend({
  server: [
    async ({ browserName: _ }, provide, { workerIndex }) => {
      const url = `http://localhost:${4300 + workerIndex}`
      const server = spawn(process.execPath, ['--disable-warning=ExperimentalWarning', 'e2e/server.js', String(4300 + workerIndex)], { stdio: ['ignore', 'ignore', 'inherit'] })
      for (let tries = 0; ; tries += 1) {
        if (await fetch(`${url}/healthz`).then((r) => r.ok, () => false)) break
        if (tries > 100 || server.exitCode !== null) throw new Error('The test server did not start.')
        await new Promise((done) => { setTimeout(done, 50) })
      }
      await provide(url)
      server.kill()
    },
    { scope: 'worker' },
  ],
  baseURL: ({ server }, provide) => provide(server),
})
export { expect } from '@playwright/test'
