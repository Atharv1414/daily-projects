import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/', '/#/colours', '/#/colour/lobster-pot', '/#/colour/pilot-cutter?time=evening', '/#/light?c=fog-bell,thrift,deep-water', '/#/calculator?colour=samphire', '/#/basket', '/#/checkout', '/#/nowhere']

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

test('buy paint end to end: calculator, colour page, basket, checkout', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/#/calculator?colour=samphire&length=5&width=4')
  await expect(page.getByRole('row', { name: /1 × 5 L/ })).toBeVisible()
  await page.getByRole('button', { name: 'Add these tins of Samphire' }).click()
  await expect(page.getByText(/Added \d tins? of Samphire/)).toBeVisible()

  await page.goto('/#/colour/lobster-pot')
  await page.getByText('Eggshell', { exact: true }).click()
  await page.getByRole('button', { name: 'Add to basket' }).click()
  await page.getByRole('link', { name: 'View basket' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Your basket')
  await expect(page.getByRole('link', { name: 'Lobster Pot, Eggshell' })).toBeVisible()

  // The basket survives a reload (localStorage).
  await page.reload()
  await expect(page.getByRole('link', { name: 'Lobster Pot, Eggshell' })).toBeVisible()

  await page.getByRole('link', { name: 'Go to checkout' }).click()
  await page.getByRole('button', { name: 'Place order (demo)' }).click()
  await expect(page.getByRole('alert')).toContainText('There is a problem')
  await page.getByLabel('Full name').fill('Morwenna Pascoe')
  await page.getByLabel('Email').fill('morwenna@example.com')
  await page.getByLabel('Address line 1').fill('4 Quay Hill')
  await page.getByLabel('Town or city').fill('Penzance')
  await page.getByLabel('Postcode').fill('TR18 4AA')
  await page.getByText('Next working day').click()
  await page.getByRole('button', { name: 'Place order (demo)' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Thank you, Morwenna')
  await expect(page.getByText(/It should arrive on/)).toBeVisible()
  await expect(page.getByLabel('0 items')).toBeVisible()
})

test('colour card filters survive a reload because they live in the address', async ({ page }) => {
  await page.goto('/#/colours')
  await page.getByText('Blues', { exact: true }).click()
  await page.getByLabel('Lightness').selectOption('dark')
  await expect(page.getByText(/^\d colours?$/)).toHaveText('2 colours')
  await page.reload()
  await expect(page.getByText(/^\d colours?$/)).toHaveText('2 colours')
  expect(page.url()).toContain('family=blues')
})

test('the fan deck is keyboard operable', async ({ page }) => {
  await page.goto('/')
  const blade = page.getByRole('link', { name: /Night Tide/ })
  await blade.focus()
  await expect(page.locator('.fan__caption')).toHaveText('Night Tide')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Night Tide')
})
