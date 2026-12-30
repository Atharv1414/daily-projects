import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/', '/?frame=2-4-5-14', '/shift', '/locking', '/bells', '/visit', '/visit?date=2027-01-03&time=10:30', '/nowhere']
const lever = (page, n) => page.getByRole('button', { name: new RegExp(`^Lever ${n} `) })

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.clock.install({ time: new Date('2026-12-30T09:00:00Z') })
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

test('nothing overflows on the smallest phones', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 })
  for (const path of PAGES) {
    await page.goto(path)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
  }
})

test('a train is refused, then let through', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Stopping train to Ashlode' }).click()
  await expect(page.getByText(/is waiting at signal 2/)).toBeVisible({ timeout: 15_000 })
  await lever(page, 2).click()
  await expect(page.getByText(/^Lever 2 will not move/)).toBeVisible()
  for (const n of [14, 5, 2, 4]) await lever(page, n).click()
  await expect(page.getByText('No train about. The kettle is on.')).toBeVisible({ timeout: 25_000 })
})

test('the train holds the gates while it is on the crossing', async ({ page }) => {
  await page.goto('/?frame=2-4-5-14')
  await page.getByRole('button', { name: 'Stopping train to Ashlode' }).click()
  await expect(page.getByRole('img', { name: /Clear: 4/ })).toBeVisible({ timeout: 15_000 }) // signal 2 has gone back to danger
  await lever(page, 2).click()
  await lever(page, 14).click()
  await expect(page.getByText('Lever 14 will not move: the train is not clear of the crossing.')).toBeVisible()
})

test('the shift starts, and can be paused', async ({ page }) => {
  await page.goto('/shift')
  await page.getByRole('button', { name: 'Take over the box' }).click()
  await expect(page.getByText('on the line')).toBeVisible({ timeout: 15_000 })
  await page.getByRole('button', { name: 'Pause' }).click()
  const clock = page.locator('.shift__clock')
  const time = await clock.textContent()
  await page.waitForTimeout(600)
  await expect(clock).toHaveText(time)
})

test('a turn can be booked', async ({ page }) => {
  await page.clock.install({ time: new Date('2026-12-30T09:00:00Z') })
  await page.goto('/')
  await page.getByRole('link', { name: 'Book a turn' }).last().click()
  await page.getByRole('radio', { name: 'Sun 3 Jan' }).check()
  await page.locator('#time input:enabled').first().check()
  await page.getByLabel('People pulling levers').selectOption('1')
  await page.getByRole('button', { name: 'Book for £18' }).click()
  await expect(page.getByRole('alert')).toBeFocused()
  await page.getByLabel('Age of the youngest').fill('12')
  await page.getByLabel('Name').fill('Ada Byron')
  await page.getByLabel('Email').fill('ada@example.com')
  await page.getByRole('button', { name: 'Book for £18' }).click()
  await expect(page.getByRole('heading', { name: 'See you up the steps' })).toBeFocused()
  await expect(page.getByText(/ASH-[A-Z]{5}/)).toBeVisible()
})
