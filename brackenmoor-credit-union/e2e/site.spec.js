import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/', '/#/borrow?amount=500&months=6', '/#/save', '/#/join', '/#/help', '/#/nowhere']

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

test('compare a loan, change the term, and the address can be shared', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: /£1,000/ }).click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('what a loan costs')
  await page.getByLabel('Over how long?').selectOption('12')
  await expect(page.getByText('Each month').locator('xpath=following-sibling::dd')).toHaveText('£94.56')
  await expect(page).toHaveURL(/amount=1000&months=12/)
  await page.reload()
  await expect(page.getByLabel('Over how long?')).toHaveValue('12')
  await expect(page.locator('.ladder__table tbody tr')).toHaveCount(4)
})

test('plan a savings jar from the keyboard', async ({ page }) => {
  await page.goto('/#/save')
  await page.getByLabel(/rainy-day pot/i).check()
  await page.getByLabel('Goal').fill('600')
  await page.getByLabel('Every month').check()
  await expect(page.locator('.plan__headline')).toContainText('a month')
  await expect(page).toHaveURL(/goal=rainy&target=600/)
})

test('join: errors are announced, then the application completes', async ({ page }) => {
  await page.goto('/#/join')
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByRole('alert')).toContainText('There are 4 problems')
  await page.getByLabel('First name').fill('Amara')
  await page.getByLabel('Last name').fill('Okafor')
  await page.getByLabel(/date of birth/i).fill('1991-04-12')
  await page.getByLabel('Email').fill('amara@example.com')
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByLabel('I live here').check()
  await page.getByLabel('Postcode', { exact: true }).fill('bk3 2lt')
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByRole('checkbox', { name: /member rules/ }).check()
  await page.getByRole('button', { name: 'Send application' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Welcome aboard, Amara.')
  await expect(page).not.toHaveURL(/Amara|okafor|example/i)
})

test('screenshots for the README', async ({ page }, info) => {
  test.skip(!process.env.SHOTS, 'Set SHOTS=1 to refresh the screenshots in docs/')
  const phone = info.project.name === 'phone'
  if (phone) {
    await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' })
    await page.goto('/#/save?goal=christmas&target=400&saved=60&freq=weekly')
    await page.locator('.saver__result').scrollIntoViewIfNeeded()
    await page.screenshot({ path: 'docs/save-phone.png', fullPage: false })
    return
  }
  await page.setViewportSize({ width: 1280, height: 860 })
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' })
  await page.goto('/')
  await page.screenshot({ path: 'docs/home-light.png' })
  await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' })
  await page.goto('/#/borrow?amount=500&months=6')
  await page.locator('.ladder').scrollIntoViewIfNeeded()
  await page.evaluate(() => window.scrollBy(0, -120))
  await page.screenshot({ path: 'docs/cost-ladder-dark.png' })
})
