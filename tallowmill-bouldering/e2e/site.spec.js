import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/', '/#/wall?circuit=purple&problem=CV-08', '/#/wall?q=nothing-matches', '/#/logbook', '/#/book', '/#/visit', '/#/nowhere']

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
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

test('find a problem on the wall, log it, and see it in the logbook', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: /11 blue problems/ }).click()
  await expect(page).toHaveURL(/circuit=blue/)
  await page.getByRole('combobox', { name: 'Section' }).selectOption('cave')
  await page.getByRole('button', { name: /CV-0/ }).first().click()
  await expect(page.locator('.wallmap__problem.is-active')).toHaveCount(1)
  await expect(page).toHaveURL(/problem=CV-/)
  await page.getByRole('button', { name: /^Sent/ }).click()
  await expect(page.getByText(/Logged .* as sent for today/)).toBeVisible()
  await page.getByRole('link', { name: 'Logbook' }).click()
  await expect(page.getByText('Problems sent').locator('xpath=following-sibling::dd')).toHaveText('1')
  await expect(page.getByRole('img', { name: /Sends per grade/ })).toBeVisible()
})

test('book a session from the keyboard after fixing errors', async ({ page }) => {
  // Prices depend on the day (weekends are peak), so book from a fixed weekday morning:
  // Wednesday 9 December 2026, 08:00 in London, when the 10:00 induction session is off-peak.
  await page.clock.install({ time: new Date('2026-12-09T08:00:00Z') })
  await page.goto('/#/book')
  await page.getByRole('button', { name: 'Confirm booking' }).click()
  await expect(page.getByRole('alert')).toContainText('There are 4 problems')
  await page.locator('.slot').filter({ hasText: 'induction' }).first().click()
  await page.getByLabel('First-timers needing an induction').fill('1')
  await page.getByLabel('Shoe hire').fill('1')
  await page.getByLabel('Name on the booking').fill('Sam Rowe')
  await page.getByLabel('Email').fill('sam@example.com')
  await page.getByLabel(/read the wall rules/).check()
  await expect(page.locator('.basket__total strong')).toHaveText(/£2[01]\.50/)
  await expect(page).toHaveURL(/slot=\d+/)
  await page.getByRole('button', { name: 'Confirm booking' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('See you on the mats, Sam.')
  await expect(page.getByText(/Booking reference TM-/)).toBeVisible()
  await expect(page).not.toHaveURL(/Sam|example/)
})

test('screenshots for the README', async ({ page }, info) => {
  test.skip(!process.env.SHOTS, 'Set SHOTS=1 to refresh the screenshots in docs/')
  if (info.project.name === 'phone') {
    await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' })
    await page.goto('/#/book?slot=18')
    await page.reload()
    await page.screenshot({ path: 'docs/book-phone-dark.png' })
    return
  }
  await page.setViewportSize({ width: 1280, height: 860 })
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' })
  await page.goto('/')
  await page.screenshot({ path: 'docs/home-light.png' })
  await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' })
  await page.goto('/#/wall?circuit=purple&problem=CV-08')
  await page.reload()
  await page.locator('.wallpage__map').scrollIntoViewIfNeeded()
  await page.evaluate(() => window.scrollBy(0, -110))
  await page.screenshot({ path: 'docs/wall-dark.png' })
})
