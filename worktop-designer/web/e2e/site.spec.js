import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'

// The browser tests replay responses recorded from the real API (contract/contract.json),
// so the site is exercised against exactly what the API returns.
const contract = JSON.parse(readFileSync(new URL('../../contract/contract.json', import.meta.url), 'utf8'))
const SAMPLE = contract.sample_ref

const PAGES = [
  '/',
  '/design',
  '/design?shape=u&runs=3000x620,1800x620,1900x620&timber=walnut&t=40&edge=bullnose&finish=hardwax&cut=sink-undermount.0.1500,hob.2.700&pc=OX4+1AA',
  '/design?shape=straight&runs=2400x1000&cut=sink-inset.0.300&pc=BT1+1AA',
  `/quote/${SAMPLE}`,
  '/timbers',
  '/workshop',
  '/no-such-page',
]

test.beforeEach(async ({ page }) => {
  let booked = false
  await page.route('**/api/**', async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const path = decodeURIComponent(url.pathname.replace(/^\/api/, '') + url.search)
    if (req.method() === 'POST' && path === '/quotes') return route.fulfill({ status: 201, json: contract.create.response })
    if (req.method() === 'POST' && path.endsWith('/booking')) {
      const body = req.postDataJSON()
      if (path.includes(SAMPLE) && body.week_start === contract.week_full.week_start) return route.fulfill({ status: 409, json: contract.week_full.response })
      booked = true
      return route.fulfill({ status: 201, json: contract.booking.response })
    }
    if (path === `/quotes/${contract.new_ref}`) return route.fulfill({ json: booked ? contract.booking.response : contract.create.response })
    const body = contract.examples[path]
    return body === undefined
      ? route.fulfill({ status: 404, json: { error: { code: 'not_found', message: `not recorded: ${path}` } } })
      : route.fulfill({ json: body })
  })
})

async function audit(page, label) {
  await expect(page.locator('.status--loading')).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), label).toBeLessThanOrEqual(0)
  const axe = await new AxeBuilder({ page }).analyze()
  expect(axe.violations.map((v) => `${label} ${v.id}: ${v.nodes[0].html}`)).toEqual([])
}

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    for (const path of PAGES) {
      await page.goto(path)
      await expect(page.locator('h1').first()).toBeVisible()
      await audit(page, path)
    }
    expect(errors).toEqual([])
  })
}

test('draw an L-shaped worktop, save it and book a workshop week', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/design?shape=straight&runs=2400x620&pc=S11+8YA')
  await page.getByRole('radio', { name: 'L-shape' }).check({ force: true })
  await expect(page).toHaveURL(/shape=l/)
  await page.getByLabel('Length').first().fill('3200')
  await expect(page).toHaveURL(/runs=3200x620/)
  await page.getByRole('button', { name: 'Add a cut-out' }).click()
  await page.getByLabel('Cut-out 1').selectOption('sink-inset')
  const offset = page.getByLabel('Centre from left or corner end')
  await offset.fill('300')
  await expect(page.getByText('1 thing to fix')).toBeVisible()
  await offset.fill('1300')
  await expect(page.getByText(/We can make this/)).toBeVisible()
  await expect(page.getByText('2 boards')).toBeVisible()
  await expect(page.getByTestId('total')).toHaveText('£1,098.00')

  await page.getByLabel('Your name').fill('Priya Shah')
  await page.getByLabel('Email').fill('priya@example.com')
  await page.getByRole('button', { name: 'Save quote' }).click()
  await expect(page).toHaveURL(new RegExp(`/quote/${contract.new_ref}$`))
  await expect(page.getByRole('heading', { name: 'Your worktop, Priya' })).toBeVisible()

  // A week that is too full is disabled; the first open one can be booked.
  const diary = page.getByRole('group', { name: 'Choose your workshop week' })
  await expect(diary.getByRole('radio').first()).toBeDisabled()
  const open = diary.locator('input[type=radio]:not([disabled])').first()
  await open.check({ force: true })
  await page.getByRole('button', { name: /Book the week of/ }).click()
  await expect(page.getByText(/booked for the week beginning/)).toBeVisible()
})

test('the drawing and the address bar stay in step', async ({ page }) => {
  await page.goto('/design')
  await page.getByRole('radio', { name: 'U-shape' }).check({ force: true })
  await expect(page.getByLabel('Length').nth(2)).toBeVisible()
  const url = page.url()
  await page.reload()
  expect(page.url()).toBe(url)
  await expect(page.getByRole('radio', { name: 'U-shape' })).toBeChecked()
  await expect(page.locator('.plan .piece')).toHaveCount(3)
})

test('screenshots', async ({ page }, info) => {
  test.skip(!process.env.SCREENSHOTS, 'set SCREENSHOTS=1 to refresh docs/*.png')
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const shots = [
    ['/', 'home', 'light'],
    ['/design?shape=u&runs=3000x620,1800x620,1900x620&timber=walnut&t=40&edge=bullnose&finish=hardwax&cut=sink-undermount.0.1500,hob.2.700&pc=S11+8YA', 'designer', 'light'],
    [`/quote/${SAMPLE}`, 'quote-dark', 'dark'],
  ]
  for (const [path, name, scheme] of shots) {
    await page.emulateMedia({ colorScheme: scheme })
    await page.goto(path)
    await expect(page.locator('.status--loading')).toHaveCount(0)
    await page.screenshot({ path: `../docs/${name}-${info.project.name}.png`, fullPage: name !== 'designer' })
  }
})
