import { readFileSync } from 'node:fs'
import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { makeAnswer } from '../tests/answer.js'

const contract = JSON.parse(readFileSync(new URL('../../contract/examples.json', import.meta.url)))

test.beforeEach(async ({ page }) => {
  const answer = makeAnswer(contract)
  await page.route('**/api/**', async (route) => {
    const request = route.request()
    const { pathname, search } = new URL(request.url())
    const [status, body] = answer(pathname.replace(/^\/api/, '') + search, {
      method: request.method(),
      headers: request.headers(),
      body: request.postDataJSON() ?? undefined,
    })
    await route.fulfill(status === 204 ? { status } : { status, json: body })
  })
})

const signIn = (page) =>
  page.addInitScript(([bench, ref, code]) => {
    sessionStorage.setItem('bench', JSON.stringify(bench))
    sessionStorage.setItem('ticket', JSON.stringify({ ref, code }))
  }, [contract.bench_token, contract.ticket.ref, contract.ticket_code])

const PAGES = [
  ['/', 'Benches still free'],
  ['/mend', 'Pick the line'],
  ['/mend?item=lamp&part=springs', 'It sounds like'],
  ['/book?item=radio&part=dial', 'mind'],
  ['/ledger', 'page 1 of'],
  ['/ledger?q=zzz', 'Nothing matches'],
  ['/ticket', 'With'],
  ['/bench', 'waiting'],
  ['/nowhere', 'bit missing'],
]

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    test.setTimeout(90_000)
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await signIn(page)
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    for (const [path, text] of PAGES) {
      await page.goto(path)
      await expect(page.getByText(text).first()).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
      const axe = await new AxeBuilder({ page }).analyze()
      expect(axe.violations.map((v) => `${path} ${v.id}: ${v.nodes[0].html}`)).toEqual([])
    }
    expect(errors).toEqual([])
  })
}

test('nothing scrolls sideways at 320 pixels', async ({ page }) => {
  await signIn(page)
  await page.setViewportSize({ width: 320, height: 700 })
  for (const [path, text] of PAGES) {
    await page.goto(path)
    await expect(page.getByText(text).first()).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
  }
})

test('from a broken toaster to a ticket and back, then cancelled', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: /Show us what/ }).click()
  await page.locator('[data-part="lever"] .d-accent').click()
  await expect(page.getByRole('heading', { name: 'It sounds like the lever and latch' })).toBeVisible()
  await page.getByRole('link', { name: 'Book a bench' }).click()
  await page.getByRole('radio', { name: /Saturday 23 January/ }).check()
  await page.getByRole('radio', { name: '11am' }).check()
  await page.getByLabel('Your first name').fill('Marguerite')
  await page.getByRole('button', { name: 'Book this bench' }).click()
  await expect(page.getByRole('heading', { name: 'See you there, Marguerite' })).toBeVisible()
  await page.reload()
  await expect(page.getByText(contract.booking.response.token)).toBeVisible()
  await page.getByRole('button', { name: /I can.t come/ }).click()
  await page.getByRole('button', { name: 'Cancel my booking' }).click()
  await expect(page.getByRole('heading', { name: 'Cancelled' })).toBeVisible()
})

test('choosing a fault works from the keyboard alone', async ({ page }) => {
  await page.goto('/mend?item=jumper')
  await page.getByRole('radio', { name: /neck has stretched/ }).focus()
  await page.keyboard.press('Space')
  await page.keyboard.press('ArrowDown')
  await expect(page.getByRole('heading', { name: 'It sounds like the body' })).toBeVisible()
  await expect(page).toHaveURL(/part=body/)
  const slider = page.getByRole('slider')
  await slider.focus()
  await page.keyboard.press('Home')
  await expect(slider).toHaveAttribute('aria-valuetext', 'In one piece')
})

test('the hero comes apart by itself, unless motion is reduced', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await page.goto('/')
  await expect(page.getByRole('slider')).toHaveValue('72')
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  expect(await page.getByRole('slider').inputValue()).toBe('72')
})

test('screenshots', async ({ page }) => {
  test.skip(!process.env.SCREENSHOTS, 'only when asked')
  await signIn(page)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.setViewportSize({ width: 1280, height: 800 })
  const shots = [['/', 'home', 'light'], ['/mend?item=radio&part=volume', 'mend', 'light'], ['/bench', 'bench-dark', 'dark']]
  for (const [path, name, colorScheme] of shots) {
    await page.emulateMedia({ colorScheme })
    await page.goto(path)
    await page.waitForLoadState('networkidle')
    await page.screenshot({ path: `../docs/${name}.png` })
  }
})
