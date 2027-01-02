import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { makeReplay } from '../tests/replay.js'

const contract = JSON.parse(readFileSync(new URL('../../contract/contract.json', import.meta.url)))
const PAGES = {
  '/': '.verdict--no',
  '/?vehicle=car': '.verdict--yes',
  '/sailings': '.sailing',
  '/sailings?day=2027-05-23': '.sailing',
  '/book?sailing=270513-3': '.verdict--yes',
  '/book?sailing=270523-3&vehicle=lorry': '.verdict--no',
  '/book': '.button',
  '/deck': 'tbody tr',
  '/islands': '.map',
  '/booking': '.lookup',
  '/nowhere': 'h1',
}

test.beforeEach(async ({ page }) => {
  const replay = makeReplay(contract)
  await page.route('**/api/**', (route) => {
    const request = route.request()
    const { status, body } = replay(request.method(), request.url(), request.postDataJSON())
    return route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
  })
})

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    for (const [path, ready] of Object.entries(PAGES)) {
      await page.goto(path)
      await expect(page.locator(ready).first()).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
      const axe = await new AxeBuilder({ page }).analyze()
      expect(axe.violations.map((v) => `${path} ${v.id}: ${v.nodes[0].html}`)).toEqual([])
    }
    expect(errors).toEqual([])
  })
}

test('from the front page to a booking and back out again', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('It won’t fit')).toBeVisible()
  await page.getByRole('radio', { name: 'Car', exact: true }).check()
  await expect(page.getByText(/It fits, in lane/)).toBeVisible()
  await page.getByRole('link', { name: 'Book this crossing' }).click()
  await page.getByLabel('Your name').fill('Sam Example')
  await page.getByLabel('Email').fill('sam@example.org')
  await page.getByRole('button', { name: 'Book this place' }).click()
  await expect(page.getByRole('heading', { name: 'You have a place' })).toBeFocused()
  const { reference, code } = contract.book_car.response
  await page.getByRole('link', { name: 'See or cancel a booking' }).click()
  await page.getByLabel('Reference').fill(reference)
  await page.getByLabel('Code').fill(code)
  await page.getByRole('button', { name: 'Find it' }).click()
  await page.getByRole('button', { name: 'Cancel this booking' }).click()
  await page.getByRole('button', { name: 'Yes, cancel it' }).click()
  await expect(page.getByRole('heading', { name: 'Cancelled' })).toBeVisible()
})

test('a vehicle can be chosen and measured with the keyboard alone', async ({ page }) => {
  await page.goto('/?vehicle=car')
  await page.getByRole('radio', { name: 'Car', exact: true }).focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByRole('radio', { name: 'Car with a roof box or bikes' })).toBeChecked()
  await page.keyboard.press('Tab')
  await expect(page.getByLabel('Length')).toBeFocused()
  await expect(page).toHaveURL(/vehicle=roofbox/)
})

test('works at 360 pixels wide', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  for (const path of Object.keys(PAGES)) {
    await page.goto(path)
    await expect(page.locator(PAGES[path]).first()).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth), path).toBeLessThanOrEqual(360)
  }
})

test('pictures for the README', async ({ page }, info) => {
  test.skip(!process.env.SHOTS, 'set SHOTS to a folder to take pictures')
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const shoot = async (name, path, options = {}) => {
    await page.goto(path)
    await expect(page.locator(PAGES[path]).first()).toBeVisible()
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({ path: `${process.env.SHOTS}/${name}-${info.project.name}.png`, ...options })
  }
  await shoot('home', '/')
  for (const [name, path] of [['full-home', '/?vehicle=car'], ['full-sailings', '/sailings'], ['full-book', '/book?sailing=270513-3'], ['full-deck', '/deck'], ['full-islands', '/islands']]) {
    await shoot(name, path, { fullPage: true })
  }
  await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' })
  await shoot('dark', '/deck')
})
