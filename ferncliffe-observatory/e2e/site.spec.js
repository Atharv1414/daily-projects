import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/', '/#/sky', '/#/sky?date=2027-06-21&t=600', '/#/visit', '/#/visit?theme=moon', '/#/schools', '/#/learn', '/#/learn/moon-phases', '/#/learn/pole-star', '/#/learn/dark-skies', '/#/book/2026-12-25', '/#/nowhere']

test.describe.configure({ timeout: 120_000 })

async function checkAll(page) {
  for (const path of PAGES) {
    await page.goto(path)
    await expect(page.locator('h1').first()).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
    const axe = await new AxeBuilder({ page }).analyze()
    expect(axe.violations.map((v) => `${path} ${v.id}: ${v.nodes[0].html}`)).toEqual([])
  }
}

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    await checkAll(page)
    expect(errors).toEqual([])
  })
}

test('red-light mode is accessible too, and is remembered', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await page.getByLabel('Red light').check()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'red')
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'red')
  await checkAll(page)
})

test('book a public evening end to end', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/#/visit')
  const first = page.locator('.session').first()
  const before = await first.locator('.session__left').textContent()
  await first.getByRole('link', { name: /^Book/ }).click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Book ')

  await page.getByLabel('Adult').fill('2')
  await page.getByLabel('Child (5 to 15)').fill('2')
  await expect(page.getByText('Family ticket applied: you save £4.')).toBeVisible()
  await page.getByRole('button', { name: 'Continue' }).click()

  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByRole('alert')).toContainText('There is a problem')
  await page.getByRole('link', { name: 'Enter the lead booker’s name' }).click()
  await expect(page.getByLabel('Full name')).toBeFocused()
  await page.getByLabel('Full name').fill('Caroline Herschel')
  await page.getByLabel('Email').fill('caroline@example.com')
  await page.getByLabel(/I have read the visiting advice/).check()
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByRole('heading', { name: 'Check your booking' })).toBeVisible()
  await page.getByRole('button', { name: 'Confirm booking (demo)' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('See you on the moor, Caroline')
  const ref = (await page.locator('.confirmation__ref strong').textContent()).trim()

  await page.getByRole('link', { name: 'Back to all dates' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Visit the observatory' })).toBeVisible()
  await expect(page.getByText(ref, { exact: true })).toBeVisible()
  const after = await page.locator('.session').first().locator('.session__left').textContent()
  expect(Number.parseInt(after, 10)).toBe(Number.parseInt(before, 10) - 4)
  await page.getByRole('button', { name: `Cancel ${ref}` }).click()
  await expect(page.getByText('No bookings in this browser yet.')).toBeVisible()
})

test('the sky chart is keyboard operable and its state is shareable', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/#/sky?date=2027-01-08&t=540')
  const slider = page.getByLabel(/^Time/)
  await slider.focus()
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('ArrowRight')
  await expect(page.locator('.controls__time')).toHaveText('21:30')
  await expect.poll(() => page.url()).toContain('t=570')
  await page.reload()
  await expect(page.locator('.controls__time')).toHaveText('21:30')
  await expect(page.getByRole('img', { name: /Sky over Ferncliffe Moor, Fri 8 Jan at 21:30/ })).toBeVisible()
  await expect(page.getByRole('rowheader', { name: 'Jupiter' })).toBeVisible()
})
