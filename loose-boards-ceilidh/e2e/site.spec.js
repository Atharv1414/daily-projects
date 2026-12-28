import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/', '/dances', '/dances/rivers?as=L0', '/dances/kettle', '/evening', '/evening?dances=', '/band', '/book', '/nowhere']

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    test.slow()
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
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
}

test('nothing spills over at 360 pixels', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  for (const path of PAGES) {
    await page.goto(path)
    await expect(page.locator('h1').first()).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
  }
})

test('the dance on the front page moves, and stops when asked', async ({ page }) => {
  await page.goto('/')
  const dancer = page.locator('.dancer').first()
  const before = await dancer.getAttribute('transform')
  await expect(dancer).not.toHaveAttribute('transform', before)
  await page.getByRole('button', { name: 'Pause' }).click()
  const paused = await dancer.getAttribute('transform')
  await page.waitForTimeout(400)
  await expect(dancer).toHaveAttribute('transform', paused)
})

test('reduced motion: nothing starts by itself, and playing goes bar by bar', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/dances/lantern')
  await page.getByLabel('Speed').selectOption({ label: 'Whizz through' })
  await page.getByRole('button', { name: 'Play' }).click()
  await expect(page.getByText('Bar 3 of 48')).toBeVisible()
  const places = await page.evaluate(async () => {
    const seen = new Set()
    const until = performance.now() + 1000
    while (performance.now() < until) {
      seen.add(document.querySelector('.dancer').getAttribute('transform'))
      await new Promise(requestAnimationFrame)
    }
    return seen.size
  })
  expect(places).toBeLessThanOrEqual(4)
})

test('from the front page to a booked evening, by keyboard where it counts', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('main').getByRole('link', { name: 'Plan your evening' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Plan your evening')

  const guests = page.getByLabel(/^Guests/)
  await guests.focus()
  await page.keyboard.press('ArrowRight')
  await expect(page).toHaveURL(/guests=72/)
  await page.getByRole('button', { name: /^Take out/ }).first().click()
  await expect(page.getByRole('heading', { name: 'Your running order' })).toBeVisible()
  await page.getByRole('link', { name: 'Ask for a date with this plan' }).click()

  await expect(page.getByLabel('Your evening and its price')).toContainText('72 guests')
  // A Wednesday next year is never taken.
  const day = new Date(Date.now() + 200 * 86_400_000)
  day.setUTCDate(day.getUTCDate() + ((3 - day.getUTCDay() + 7) % 7))
  await page.getByLabel('Date of your event').fill(day.toISOString().slice(0, 10))
  await page.getByLabel('How far is it?').selectOption('near')
  await expect(page.getByRole('table')).toContainText('£660')
  await page.getByRole('button', { name: 'Ask for this date' }).click()
  await expect(page.getByRole('alert')).toBeFocused()
  await page.getByLabel('Name of the hall').fill('The Drill Hall')
  await page.getByLabel('Your name').fill('Sam Example')
  await page.getByLabel('Email').fill('sam@example.com')
  await page.getByRole('button', { name: 'Ask for this date' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('That would be a yes')
})
