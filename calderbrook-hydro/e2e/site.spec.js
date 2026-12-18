import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/#/', '/#/river?day=2026-02-11', '/#/river?q=0.70', '/#/shares?amount=2500', '/#/fund', '/#/fund?q=zzzz', '/#/visit?month=2027-04', '/#/missing']

async function openNavIfPhone(page) {
  const menu = page.getByRole('button', { name: 'Menu' })
  if (await menu.isVisible()) await menu.click()
}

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

test('the theme button overrides the system theme and passes axe', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' })
  await page.goto('/#/river')
  await openNavIfPhone(page)
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  const axe = await new AxeBuilder({ page }).analyze()
  expect(axe.violations.map((v) => v.id)).toEqual([])
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
})

test('book a walk to the weir from the home page', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await openNavIfPhone(page)
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Visit' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Walk down to the screw house')
  await page.getByRole('button', { name: 'June' }).click()
  await expect(page).toHaveURL(/month=2027-06/)

  await page.getByRole('button', { name: /^Book / }).click()
  await expect(page.getByRole('alert')).toBeFocused()

  const open = page.locator('.slot:not(.slot--full)').first()
  await open.click()
  await page.getByLabel('How many of you?').selectOption('4')
  await page.getByLabel('Lead name').fill('Bryony Holt')
  await page.getByLabel('Email for the reminder').fill('bryony@example.co.uk')
  await page.getByRole('button', { name: /^Book / }).click()
  await expect(page.getByRole('heading', { name: 'You’re booked, Bryony Holt' })).toBeFocused()
  await expect(page.getByText(/^Reference CB-/)).toBeVisible()

  await page.getByRole('button', { name: 'Book another walk' }).click()
  await expect(page.locator('.slot__left').first()).toBeVisible()
})

test('the river explorer keeps its state in the address', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/#/river?day=2025-12-18')
  await page.getByRole('button', { name: 'Day after' }).click()
  await expect(page).toHaveURL(/day=2025-12-19/)
  const slider = page.locator('#flow-slider')
  await slider.focus()
  await page.keyboard.press('End')
  await expect(page).toHaveURL(/q=22\.00/)
  await expect(page.getByRole('status')).toContainText('Lifted for the flood')
  await page.reload()
  await expect(page.getByRole('status')).toContainText('Lifted for the flood')
})

test('the share calculator and register-interest form work by keyboard', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/#/shares')
  await page.getByLabel('Amount to invest').fill('20001')
  await expect(page.getByText(/The largest holding is £20,000/)).toBeVisible()
  await page.getByLabel('Amount to invest').fill('3000')
  await expect(page).toHaveURL(/amount=3000/)
  await expect(page.getByRole('table')).toContainText('£3,000.00')

  await page.getByLabel('Full name').fill('Ruth Akroyd')
  await page.getByLabel('Email').fill('ruth@example.co.uk')
  await page.getByLabel('Postcode').fill('HX7 8AD')
  await page.getByLabel('I am 16 or over').check()
  await page.getByLabel(/I understand my capital is at risk/).check()
  await page.getByRole('button', { name: 'Register interest' }).press('Enter')
  await expect(page.getByRole('heading', { name: 'Thank you, Ruth Akroyd' })).toBeVisible()
})

test('screenshots for the README', async ({ page }, info) => {
  test.skip(!process.env.SHOTS, 'only when SHOTS=1')
  const name = info.project.name
  const shoot = async (path, file, scheme, fullPage = false) => {
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    await page.goto('/')
    await page.evaluate((s) => localStorage.setItem('calderbrook-theme', s), scheme)
    await page.goto(path)
    await page.reload()
    await page.screenshot({ path: `docs/${file}-${name}.png`, fullPage })
  }
  await shoot('/#/', 'home', 'light')
  await shoot('/#/river?day=2026-02-11', 'river', 'light', name === 'phone')
  await shoot('/#/shares?amount=2500', 'shares-dark', 'dark')
  await shoot('/#/fund', 'fund-dark', 'dark')
  await shoot('/#/visit?month=2027-04', 'visit', 'light')
})
