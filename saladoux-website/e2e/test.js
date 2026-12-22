import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { test as base } from '@playwright/test'

export const PASSWORD = 'only for these tests'

/** Runs the built site with these settings. Returns { url, stop }, or throws with what it said if it would not start. */
export async function serve(port, settings = {}) {
  const url = `http://localhost:${port}`
  const env = { ...process.env, E2E: JSON.stringify({ PORT: port, PUBLIC_URL: url, STAFF_PASSWORD: PASSWORD, ...settings }) }
  const server = spawn(process.execPath, ['--disable-warning=ExperimentalWarning', 'e2e/server.js'], { stdio: ['ignore', 'ignore', 'pipe'], env })
  let said = ''
  server.stderr.on('data', (chunk) => { said += chunk })
  for (let tries = 0; ; tries += 1) {
    if (await fetch(`${url}/healthz`).then((r) => r.ok, () => false)) break
    if (tries > 200 || server.exitCode !== null) {
      server.kill()
      throw new Error(`The site did not start. ${said}`)
    }
    await new Promise((done) => { setTimeout(done, 50) })
  }
  const stop = async () => {
    const ended = once(server, 'exit')
    server.kill('SIGTERM')
    const [code] = await ended
    if (code !== 0) throw new Error(`The site did not stop cleanly (${code}). ${said}`)
  }
  return { url, stop }
}

/** Gives each worker its own server and empty database, so tests run side by side without taking each other's collection times. */
export const test = base.extend({
  server: [
    async ({ browserName: _ }, provide, { workerIndex }) => {
      const { url, stop } = await serve(4300 + workerIndex)
      await provide(url)
      await stop()
    },
    { scope: 'worker' },
  ],
  baseURL: ({ server }, provide) => provide(server),
})
export { expect } from '@playwright/test'

export async function signIn(page) {
  await page.goto('/staff')
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByRole('button', { name: 'Sign out' }).waitFor()
}

export async function buildBowl(page) {
  await page.goto('/order?size=small')
  await page.getByRole('checkbox', { name: /Sumac tomatoes/ }).check()
  await page.getByRole('checkbox', { name: /Squash and kale orzo/ }).check()
  await page.getByRole('button', { name: /Add to order/ }).click()
  await page.getByRole('heading', { level: 1, name: 'Your order' }).waitFor()
}

export async function fillDetails(page, time = '12.15pm') {
  await page.getByRole('radio', { name: time, exact: true }).check()
  await page.getByLabel('Name').fill('Priya Shah')
  await page.getByLabel('Email').fill('priya@example.com')
  await page.getByLabel('Phone').fill('07700 900456')
}

/** Pages update by themselves every few seconds, and at once when someone comes back to them. This does the second, to save waiting. */
export const refresh = (page) => page.evaluate(() => { document.dispatchEvent(new Event('visibilitychange')) })
