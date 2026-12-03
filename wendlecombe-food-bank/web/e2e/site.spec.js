import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'

// The browser tests replay responses recorded from the real API (contract/examples.json),
// so the site is exercised against exactly what the API returns.
const contract = JSON.parse(readFileSync(new URL('../../contract/examples.json', import.meta.url), 'utf8'))
const VOLUNTEER = contract.tokens.volunteer

const PAGES = ['/', '/give', '/give?list=tea,uht-milk&show=all', '/help', '/impact', '/volunteer', '/no-such-page']

test.beforeEach(async ({ page }) => {
  await page.route('**/api/**', async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const path = decodeURIComponent(url.pathname.replace(/^\/api/, '') + url.search)
    const auth = req.headers().authorization
    if (path === '/whoami') {
      if (auth === `Bearer ${contract.tokens.volunteer}`) return route.fulfill({ json: { role: 'volunteer' } })
      if (auth === `Bearer ${contract.tokens.coordinator}`) return route.fulfill({ json: { role: 'coordinator' } })
      return route.fulfill({ status: 401, json: { error: { code: 'unauthorised', message: 'that token is not recognised' } } })
    }
    if (req.method() === 'POST') {
      const body = req.postDataJSON()
      if (path === '/parcels/plan') {
        if (body.voucher === contract.needs_review.request.voucher && !body.override_review) {
          return route.fulfill({ status: 409, json: contract.needs_review.response })
        }
        return route.fulfill({ json: contract.plan.response })
      }
      if (path === '/parcels') return route.fulfill({ status: 201, json: contract.pack.response })
      if (path === '/donations') return route.fulfill({ status: 201, json: contract.donation.response })
      return route.fulfill({ status: 404, json: { error: { code: 'not_found', message: 'no such action' } } })
    }
    const body = contract.examples[path]
    return body === undefined
      ? route.fulfill({ status: 404, json: { error: { code: 'not_found', message: `not recorded: ${path}` } } })
      : route.fulfill({ json: body })
  })
})

async function signIn(page) {
  await page.goto('/volunteer')
  await page.getByLabel('Volunteer code').fill(VOLUNTEER)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Signed in as a')).toBeVisible()
}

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
    await signIn(page)
    for (const tab of ['', '?tab=weigh', '?tab=stock']) {
      await page.goto(`/volunteer${tab}`)
      await expect(page.getByRole('tablist')).toBeVisible()
      await audit(page, `/volunteer${tab}`)
    }
    expect(errors).toEqual([])
  })
}

test('the home page shows the shelf and what is needed', async ({ page }) => {
  await page.goto('/')
  const shelf = page.getByRole('list', { name: 'Stock on our shelves today' })
  await expect(shelf.getByRole('listitem')).toHaveCount(10)
  const first = contract.examples['/shelf'].needs[0]
  await expect(page.locator('.needs__name').first()).toHaveText(first.label)
  await page.getByRole('link', { name: 'Make a shopping list' }).click()
  await expect(page).toHaveURL(/\/give$/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Give food')
})

test('a shopping list survives in the link', async ({ page }) => {
  await page.goto('/give')
  const checkboxes = page.locator('.pick__item input')
  await checkboxes.nth(0).check()
  await checkboxes.nth(1).check()
  await expect(page).toHaveURL(/list=/)
  const url = page.url()
  await page.goto(url)
  await expect(page.locator('.list__items li')).toHaveCount(2)
  await page.locator('.list__items').getByRole('button').first().click()
  await expect(page.locator('.list__items li')).toHaveCount(1)
})

test('a volunteer packs a parcel from a referral', async ({ page }) => {
  await signIn(page)
  const code = contract.plan.request.voucher
  await page.getByRole('button', { name: new RegExp(code) }).click()
  await expect(page).toHaveURL(new RegExp(`voucher=${code}`))
  await expect(page.getByRole('heading', { name: `Parcel for ${code}` })).toBeVisible()
  await expect(page.locator('.pick-list__line').first()).toBeVisible()
  await page.getByRole('button', { name: 'Pack this parcel' }).click()
  await expect(page.getByRole('status').filter({ hasText: contract.pack.response.id })).toBeVisible()
})

test('a household over the allowance is held for a coordinator', async ({ page }) => {
  await signIn(page)
  const code = contract.needs_review.request.voucher
  await page.getByRole('button', { name: new RegExp(code) }).click()
  await expect(page.getByRole('alert')).toContainText('coordinator')
  await expect(page.getByRole('button', { name: 'Pack this parcel' })).toHaveCount(0)
})

test('weighing in a donation checks the form and shows a receipt', async ({ page }) => {
  await signIn(page)
  await page.getByRole('tab', { name: 'Weigh in donations' }).click()
  await page.getByRole('button', { name: 'Add to stock' }).click()
  await expect(page.getByText('Choose where the donation came from.')).toBeVisible()
  await expect(page.getByLabel('Where it came from')).toBeFocused()
  await page.getByLabel('Where it came from').selectOption('public')
  await page.getByLabel('Donor or collection point').fill('Drop-in donation')
  await page.getByLabel('Item 1').selectOption('uht-milk')
  await page.getByLabel('How many').fill('6')
  await page.getByLabel('Best before').fill('2027-02-14')
  await page.getByRole('button', { name: 'Add to stock' }).click()
  await expect(page.locator('.receipt__id')).toHaveText(contract.donation.response.id)
  await expect(page.getByText('Not added to stock')).toBeVisible()
})

// `SCREENSHOTS=1 npx playwright test -g screenshots --project desktop` refreshes docs/*.png.
test('screenshots for the README', async ({ page }) => {
  test.skip(!process.env.SCREENSHOTS, 'only when refreshing the README images')
  const shot = async (name, path, { scheme = 'light', width = 1280, height = 900, full = true } = {}) => {
    await page.setViewportSize({ width, height })
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    await page.goto(path)
    await expect(page.locator('.status--loading')).toHaveCount(0)
    await page.screenshot({ path: `../docs/${name}.png`, fullPage: full })
  }
  await shot('home', '/')
  await shot('give-dark', '/give?list=coffee,tea,uht-milk', { scheme: 'dark' })
  await signIn(page)
  await page.goto(`/volunteer?voucher=${contract.plan.request.voucher}`)
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.locator('.pick-list__line').first()).toBeVisible()
  await page.screenshot({ path: '../docs/phone-pack.png', fullPage: true })
})
