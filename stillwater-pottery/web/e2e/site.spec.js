import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['#/studio', '#/planner', '#/glazes', '#/diary']

for (const scheme of ['light', 'dark']) {
  for (const path of PAGES) {
    test(`${path} has no axe violations in ${scheme} mode`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: scheme })
      await page.goto(`/${path}`)
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      const results = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze()
      expect(results.violations).toEqual([])
    })
  }
}

for (const path of PAGES) {
  test(`${path} does not scroll sideways`, async ({ page }) => {
    await page.goto(`/${path}`)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    // The page itself must not scroll sideways. A deliberate scroller inside the
    // page — the glaze wall — is allowed, so the check is whether the window moves,
    // not whether any element is wider than the viewport.
    const result = await page.evaluate(() => {
      window.scrollTo(400, 0)
      const moved = window.scrollX
      window.scrollTo(0, 0)
      return { moved, overflow: document.body.scrollWidth - document.documentElement.clientWidth }
    })
    expect(result.moved).toBe(0)
    expect(result.overflow).toBeLessThanOrEqual(1)
  })
}

test('a member plans a firing and sees the cone it earns', async ({ page }) => {
  await page.goto('/#/planner')
  const verdict = page.getByRole('list', { name: 'What this programme does' })
  await expect(verdict).toContainText('Cone 6')
  await expect(page.getByText(/nothing to worry about/i)).toBeVisible()

  // Race through the quartz inversion and the planner should say so.
  const rate = page.getByLabel('Step 2 rate, in degrees per hour')
  await rate.fill('250')
  await expect(page.getByText(/through the quartz inversion/i)).toBeVisible()

  // The programme is in the address, so it can be shared.
  await rate.blur()
  await expect(page).toHaveURL(/p=120-60-30/)
})

test('a member reads the glaze wall and books shelf space', async ({ page }) => {
  await page.goto('/#/glazes')
  const tile = page.getByRole('table').getByRole('button').first()
  await tile.click()
  await expect(page.getByText(/run risk/i)).toBeVisible()

  await page.goto('/#/diary')
  await page.getByRole('button', { name: /book space/i }).first().click()
  await expect(page.getByRole('heading', { name: /book shelf space/i })).toBeVisible()

  await page.getByLabel(/member reference/i).fill('bob')
  await page.getByRole('button', { name: /hold this space/i }).click()
  await expect(page.getByRole('alert')).toContainText(/SW-0421/)

  await page.getByLabel(/member reference/i).fill('SW-0421')
  await page.getByRole('button', { name: /hold this space/i }).click()
  await expect(page.getByRole('status')).toContainText(/SF-/)
})

test('the navigation keeps working from the keyboard', async ({ page }) => {
  await page.goto('/')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: /skip to the content/i })).toBeFocused()
  await page.getByRole('link', { name: 'Kiln diary' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Kiln diary')
  await expect(page).toHaveTitle(/Kiln diary/)
})
