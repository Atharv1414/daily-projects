import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/', '/play', '/play?s=the-double&broom=-0.4&speed=3.15&turn=in&sweep=0', '/ice?hours=6', '/league', '/league?team=singh', '/try', '/try?date=2027-01-09', '/nowhere']
const NOW = new Date('2027-01-01T09:00:00Z')

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.clock.setFixedTime(NOW)
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    for (const path of PAGES) {
      await page.goto(path)
      await expect(page.locator('h1').first()).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
      const axe = await new AxeBuilder({ page }).analyze()
      expect(axe.violations.map((v) => `${path} ${v.id}: ${v.nodes[0].html}`)).toEqual([])
    }
    expect(errors).toEqual([])
  })

  test(`the skip’s answer and a thrown stone are accessible too: ${scheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    await page.goto('/play?s=hit-and-stay')
    await page.getByRole('button', { name: 'Ask the skip' }).click()
    await page.getByRole('button', { name: 'Set up this shot' }).click({ timeout: 20_000 })
    await page.getByRole('button', { name: 'Throw the stone' }).click()
    await expect(page.getByText('Made it.')).toBeVisible()
    const axe = await new AxeBuilder({ page }).analyze()
    expect(axe.violations.map((v) => `${v.id}: ${v.nodes[0].html}`)).toEqual([])
  })
}

test('nothing overflows on the smallest phones', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 })
  for (const path of PAGES) {
    await page.goto(path)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
  }
})

test('a stone is thrown, swept on the way, and scores', async ({ page }) => {
  await page.goto('/?broom=-0.9&speed=2.05&turn=in&sweep=0') // on its own this stops short
  await page.getByRole('button', { name: 'Throw the stone' }).click()
  await page.getByRole('button', { name: 'Sweep!' }).click()
  await expect(page.getByRole('button', { name: 'Sweeping' })).toBeVisible()
  await expect(page.getByRole('status')).toContainText('Red scores 1.', { timeout: 15_000 })
})

test('the broom can be placed by pointing at the ice, and by keyboard', async ({ page }) => {
  await page.goto('/')
  const ice = page.getByRole('img', { name: /^The rings from above/ })
  const box = await ice.boundingBox()
  await ice.click({ position: { x: box.width * 0.3, y: box.height * 0.25 } })
  await expect(page.getByText(/^1\.[12]\d m above the centre line$/)).toBeVisible()
  const broom = page.getByRole('slider', { name: /Broom/ })
  await broom.focus()
  await page.keyboard.press('Home')
  await expect(broom).toHaveAttribute('aria-valuetext', '2.20 m above the centre line')
})

test('a place can be booked from the front page', async ({ page }) => {
  await page.clock.setFixedTime(NOW)
  await page.goto('/')
  await page.getByRole('link', { name: 'Sat 9 Jan' }).click()
  await expect(page.getByRole('radio', { name: /Sat 9 Jan/ })).toBeChecked()
  await page.getByLabel('Adults').selectOption('2')
  await page.getByRole('button', { name: 'Book for £28' }).click()
  await expect(page.getByRole('alert')).toBeFocused()
  await page.getByRole('radio', { name: /Standing, with a stick/ }).check()
  await page.getByLabel('Name').fill('Ada Byron')
  await page.getByLabel('Email').fill('ada@example.com')
  await page.getByRole('button', { name: 'Book for £28' }).click()
  await expect(page.getByRole('heading', { name: 'See you on the ice' })).toBeFocused()
  await expect(page.getByText(/ICE-[A-Z]{5}/)).toBeVisible()
})
