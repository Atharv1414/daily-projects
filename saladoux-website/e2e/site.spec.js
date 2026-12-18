import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/', '/#/menu', '/#/menu?diet=vegan', '/#/build', '/#/lunch-plans', '/#/visit', '/#/about', '/#/basket', '/#/order', '/#/nowhere']

// A Friday lunchtime in Exeter, so opening hours and collection slots are the same on every run.
const LUNCHTIME = new Date('2026-12-18T12:07:00Z')

test.describe.configure({ timeout: 90_000 })
test.beforeEach(async ({ page }) => {
  await page.clock.install({ time: LUNCHTIME })
})

async function check(page, name) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${name} scrolls sideways`).toBeLessThanOrEqual(0)
  const axe = await new AxeBuilder({ page }).analyze()
  expect(axe.violations.map((v) => `${name} ${v.id}: ${v.nodes[0].html}`)).toEqual([])
}

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    for (const path of PAGES) {
      await page.goto(path)
      await expect(page.locator('h1').first()).toBeVisible()
      await check(page, path)
    }
    expect(errors).toEqual([])
  })
}

test('animations run without errors and leave the text readable', async ({ page }) => {
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toHaveAccessibleName('Mediterranean salads, piled your way, on Paris Street.')
  await page.mouse.wheel(0, 2000)
  await page.clock.runFor(1500)
  await expect(page.getByRole('heading', { name: 'How a bowl works' })).toBeVisible()
  expect(errors).toEqual([])
})

test('works at 360 pixels wide, with a menu', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  for (const path of PAGES) {
    await page.goto(path)
    await expect(page.locator('h1').first()).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
  }
  await page.goto('/')
  const toggle = page.getByRole('button', { name: 'Menu' })
  await toggle.click()
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Lunch plans' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Lunch plans')
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
})

test('build a bowl, add a drink and a plan, reload and write the WhatsApp pre-order', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/#/build')
  await page.getByRole('radio', { name: /Large/ }).check()
  for (const name of [/Sumac tomatoes/, /Peas and green beans/, /Cous cous/, /Squash and kale orzo/, /Balsamic beetroot/]) {
    await page.getByRole('checkbox', { name }).check()
  }
  await page.getByRole('checkbox', { name: /^Tofu/ }).check()
  await page.getByRole('checkbox', { name: /Sourdough pitta/ }).check()
  await page.getByRole('button', { name: 'Add bowl to order' }).click()

  await page.goto('/#/menu')
  await page.getByRole('button', { name: 'Add Coffee' }).click()

  await page.goto('/#/lunch-plans')
  await page.getByRole('button', { name: 'Add plan to order' }).click()
  await expect(page.getByLabel('3 items')).toBeVisible()

  await page.reload()
  await expect(page.getByLabel('3 items')).toBeVisible()

  await page.goto('/#/basket')
  // £14 large bowl + £3 tofu + £2.50 pitta + £3.20 coffee + £171 plan
  const submit = page.getByRole('button', { name: 'Write my WhatsApp pre-order · £193.70' })
  await submit.click()
  await page.getByRole('link', { name: 'Choose a collection day.' }).click()
  await expect(page.getByLabel('Collection day')).toBeFocused()
  await page.getByLabel('Collection day').selectOption('2026-12-19')
  await page.getByLabel('Time').selectOption('11:30')
  await page.getByLabel('Name').fill('Priya Shah')
  await page.getByLabel('Phone').fill('07700 900456')
  await page.getByLabel(/Allergies or notes/).fill('No sesame, please')
  await submit.click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Nearly there, Priya')
  await expect(page.getByLabel('Your message')).toHaveValue(/Collection: Saturday 19 December at 11:30/)
  await page.getByRole('button', { name: 'Copy message' }).click()
  await expect(page.getByRole('status')).toContainText(/Copied|Could not copy/)
  await check(page, 'pre-order message')
})
