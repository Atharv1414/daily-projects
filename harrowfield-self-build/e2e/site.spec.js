import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/', '/#/plots', '/#/plots/3?d=courtyard&b=3&day=355&t=720', '/#/plots/1', '/#/guide', '/#/enquire?plot=12', '/#/missing']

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

test('choose a plot, design a house, check the sun and enquire', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: 'See available plots' }).click()
  await expect(page.getByRole('status')).toHaveText('8 plots shown')
  await page.getByLabel('Garden faces').selectOption('south')
  await expect(page.getByRole('status')).toHaveText('4 plots shown')
  await page.getByRole('link', { name: 'Plot 12' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Plot 12')

  await page.getByText('Gable Pair', { exact: true }).click()
  await page.getByRole('radio', { name: /4 bed/ }).check()
  await expect(page).toHaveURL(/d=gablepair/)
  await expect(page).toHaveURL(/b=4/)
  await page.getByRole('button', { name: '21 Dec' }).click()
  await expect(page.getByText('Garden, average sun on 21 December')).toBeVisible()
  await expect(page.getByText(/BRE garden test/)).toBeVisible()

  // The configuration survives a reload because it lives in the address.
  await page.reload()
  await expect(page.getByRole('radio', { name: /Gable Pair/ })).toBeChecked()

  await page.getByRole('button', { name: 'Save to shortlist' }).click()
  await page.getByRole('link', { name: 'Enquire about plot 12' }).click()
  await expect(page.getByRole('checkbox', { name: /Plot 12/ })).toBeChecked()
  await page.getByRole('button', { name: 'Send enquiry' }).click()
  await expect(page.getByRole('alert')).toContainText('Enter your name')
  await page.getByLabel('Full name').fill('Ada Okafor')
  await page.getByLabel('Email').fill('ada@example.com')
  await page.getByLabel(/Total budget/).selectOption('£450,000–£550,000')
  await page.getByRole('radio', { name: 'Cash' }).check()
  await page.getByRole('button', { name: 'Send enquiry' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Thank you, Ada')
  await expect(page.getByText(/HL-[0-9A-Z]{7}/)).toBeVisible()
})
