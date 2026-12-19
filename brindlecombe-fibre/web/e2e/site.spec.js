import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'

const contract = JSON.parse(readFileSync(new URL('../../contract/contract.json', import.meta.url)))
const R = contract.responses
const S = contract.samples
const CHECK = `/check?postcode=${encodeURIComponent(S.postcode)}`
const PAGES = ['/', '/check', CHECK, `${CHECK}&premise=${S.free_premise}`, '/areas/BC-03', '/areas/BC-05', '/build', '/how-it-works', '/nowhere']

/** The API is replayed from contract.json: responses recorded from the real FastAPI app. */
async function mockApi(page) {
  let pledged = false
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    const path = url.pathname.replace(/^\/api/, '')
    const reply = (body, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
    if (path === '/town') return reply(R.town)
    if (path === '/plans') return reply(R.plans)
    if (path === '/areas/BC-03') return reply(pledged ? R.area_station_hill_after : R.area_station_hill)
    if (path === '/areas/BC-05') return reply(R.area_upper_brindle)
    if (path === '/premises') {
      return url.searchParams.get('postcode') === S.postcode ? reply(R.premises_lookup) : reply(R.postcode_unknown, 404)
    }
    if (path === '/streets') return reply(R.street_search)
    if (path === '/schedule') return reply(pledged ? R.schedule_after : R.schedule_before)
    if (path === '/timeline') return reply(R.timeline)
    if (path === '/pledges') {
      pledged = true
      return reply(R.pledge_created, 201)
    }
    return reply({ message: 'not mocked' }, 500)
  })
}

test.beforeEach(async ({ page }) => {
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
      if (path === '/') await expect(page.locator('.league__row').first()).toBeVisible()
      if (path.startsWith('/areas/')) await expect(page.locator('.ribbon').first()).toBeVisible()
      if (path.includes('premise=')) await expect(page.locator('.plan').first()).toBeVisible()
      if (path === '/build') await expect(page.locator('.chart svg')).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
      const axe = await new AxeBuilder({ page }).analyze()
      expect(axe.violations.map((v) => `${path} ${v.id}: ${v.nodes[0].html}`)).toEqual([])
    }
    expect(errors).toEqual([])
  })
}

test('a resident finds their address, pledges and tips their area into the build', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Your postcode').fill(S.postcode.toLowerCase())
  await page.getByRole('button', { name: 'Check my address' }).click()
  await expect(page).toHaveURL(new RegExp(`postcode=${encodeURIComponent(S.postcode).replace('%20', '(%20|\\+)')}`))
  const free = R.premises_lookup.premises.find((p) => p.id === S.free_premise)
  await page.getByLabel(free.address, { exact: true }).check()
  await page.getByRole('button', { name: 'Pledge for this address' }).click()
  await expect(page.getByRole('alert').first()).toContainText('Choose a plan')
  await page.getByText('Town 500').click()
  await expect(page.getByRole('region', { name: 'What your pledge does' })).toContainText('tip Station Hill')
  await page.getByLabel('Your name').fill('Sam Example')
  await page.getByLabel('Email').fill('sam@example.org')
  await page.getByRole('checkbox').check()
  await page.getByRole('button', { name: 'Pledge for this address' }).click()
  const status = page.getByRole('status')
  await expect(status).toContainText(R.pledge_created.reference)
  await expect(status).toContainText('booked for January 2027')
  await status.getByRole('link', { name: 'See Station Hill' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Station Hill')
  await expect(page.locator('.chip')).toContainText('Build confirmed')
})

test('the map and keyboard reach an area page', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: /^Upper Brindle: / }).focus()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/\/areas\/BC-05/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Upper Brindle')
})

test('the build chart remembers the chosen area in the address', async ({ page }) => {
  await page.goto('/build')
  await page.getByLabel('Area').selectOption('BC-05')
  await expect(page).toHaveURL(/area=BC-05/)
  await page.reload()
  await expect(page.getByLabel('Area')).toHaveValue('BC-05')
})

test('screenshots for the README', async ({ page }, info) => {
  test.skip(!process.env.SHOTS, 'set SHOTS=1 to refresh docs/ screenshots')
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const name = info.project.name
  await page.goto('/')
  await expect(page.locator('.league__row').first()).toBeVisible()
  await page.screenshot({ path: `../docs/home-${name}.png`, fullPage: false })
  if (name === 'desktop') {
    await page.goto(`${CHECK}&premise=${S.free_premise}`)
    await page.getByText('Town 500').click()
    await page.screenshot({ path: '../docs/pledge-desktop.png' })
    await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' })
    await page.goto('/areas/BC-03')
    await expect(page.locator('.ribbon').first()).toBeVisible()
    await page.screenshot({ path: '../docs/area-dark.png' })
  }
})
