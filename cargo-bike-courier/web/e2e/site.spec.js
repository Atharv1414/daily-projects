import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'

const contract = JSON.parse(readFileSync(new URL('../../contract/contract.json', import.meta.url)))
const R = contract.responses
const PAGES = ['/', '/send', '/track', `/track/${contract.samples.on_its_way}`, '/riders', '/co-op', '/nowhere']

/** The API is replayed from contract.json: responses recorded from the real FastAPI app. */
async function mockApi(page) {
  let signedIn = false
  let claimed = false
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    const path = url.pathname.replace(/^\/api/, '')
    const method = route.request().method()
    const reply = (body, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
    if (path === '/slots') return reply(R.slots)
    if (method === 'POST' && path === '/jobs') return reply(R.booking, 201)
    if (path === `/jobs/${R.booking.code}`) return reply(R.booking)
    if (path === `/jobs/${contract.samples.on_its_way}`) return reply(R.track_on_its_way)
    if (path === '/riders') return reply(R.riders)
    if (path === '/riders/login') {
      signedIn = true
      return reply(R.login)
    }
    if (path === '/board') return reply(signedIn && claimed ? R.board_after : R.board_before)
    if (path === '/board/claim-next') {
      claimed = true
      return reply(R.claim_next)
    }
    if (path.endsWith('/advance')) return reply(R.advance)
    if (path === '/stats') return reply(R.stats)
    if (path.startsWith('/jobs/')) return reply(R.track_not_found, 404)
    return reply({ message: 'not mocked' }, 500)
  })
}

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(new Date(2026, 11, 12, 10, 40))
  await mockApi(page)
})

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    for (const path of PAGES) {
      await page.goto(path)
      await expect(page.locator('h1').first()).toBeVisible()
      if (path === '/co-op') await expect(page.locator('table').first()).toBeVisible()
      if (path.startsWith('/track/')) await expect(page.locator('.timeline')).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
      const axe = await new AxeBuilder({ page }).analyze()
      expect(axe.violations.map((v) => `${path} ${v.id}: ${v.nodes[0].html}`)).toEqual([])
    }
    expect(errors).toEqual([])
  })
}

test('a sender gets a price, books a slot and lands on tracking', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: 'Get a price' }).click()
  await expect(page).toHaveURL(/\/send/)
  await page.locator('#pickup').selectOption('station')
  await page.locator('#dropoff').selectOption('heights')
  await expect(page.getByRole('region', { name: 'Your price' })).toContainText(/£\d+\.\d\d/)
  await page.getByRole('button', { name: 'Book this delivery' }).click()
  await expect(page.getByRole('alert').first()).toContainText('Choose a collection slot')
  await page.getByRole('button', { name: /Mon 14 Dec/ }).click()
  await page.getByText('08:00-10:00').click()
  await page.getByLabel('Sender').fill('Station Bike Hub')
  await page.getByLabel('Recipient').fill('Nadia P.')
  await page.getByRole('button', { name: 'Book this delivery' }).click()
  await expect(page).toHaveURL(new RegExp(`/track/${R.booking.code}`))
  await expect(page.getByRole('status')).toContainText(R.booking.code)
})

test('a shared quote link opens with the same price', async ({ page }) => {
  await page.goto('/send?from=station&to=brewery&size=crate&kg=30&speed=same_day')
  await expect(page.getByText(/We avoid Kirk Brow/)).toBeVisible()
  await expect(page.getByLabel('Weight in kg')).toHaveValue('30')
})

test('a rider signs in, takes the next job and collects it', async ({ page }) => {
  await page.goto('/riders')
  await page.getByLabel('Rider').selectOption(String(R.login.rider.id))
  await page.getByLabel('PIN').fill('2468')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: /Morning, Tom/ })).toBeVisible()
  await page.getByRole('button', { name: 'Take the next job' }).click()
  await expect(page.getByRole('status')).toContainText(R.claim_next.code)
  await expect(page.getByRole('heading', { name: /In your bag/ })).toBeVisible()
})

test('a mistyped tracking code is caught in the browser', async ({ page }) => {
  await page.goto('/track')
  await page.getByLabel('Tracking code').fill('ss-12345')
  await page.getByRole('button', { name: 'Track' }).click()
  await expect(page.getByText(/check for a typo/)).toBeVisible()
})
