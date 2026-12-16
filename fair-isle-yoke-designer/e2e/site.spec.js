import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/', '/#/design', '/#/design?s=8&t=20x24&y=gorse&b=star-madder-fleece-gorse.x4h2_a5-peat-haar-haar', '/#/design?b=', '/#/yarn', '/#/yarn?tone=none', '/#/tension', '/#/visit', '/#/basket', '/#/nowhere']

test.describe.configure({ timeout: 90_000 })

async function check(page, name) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${name} scrolls sideways`).toBeLessThanOrEqual(0)
  const axe = await new AxeBuilder({ page }).analyze()
  expect(axe.violations.map((v) => `${name} ${v.id}: ${v.nodes[0].html}`)).toEqual([])
}

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    for (const path of PAGES) {
      await page.goto(path)
      await expect(page.locator('h1').first()).toBeVisible()
      await check(page, path)
    }
    expect(errors).toEqual([])
  })
}

test('works at 360 pixels wide', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  for (const path of PAGES) {
    await page.goto(path)
    await expect(page.locator('h1').first()).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
  }
})

test('design a yoke, share it, buy the kit and order it', async ({ page, context }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await page.getByRole('radio', { name: /Berry Hill/ }).check()
  await page.getByRole('link', { name: 'Make it yours' }).click()
  await expect(page.getByRole('heading', { name: 'Berry Hill: the pattern' })).toBeVisible()

  // Draw on the chart by dragging across the top row.
  await page.getByRole('button', { name: /1. Stitching/ }).click()
  await page.getByRole('button', { name: 'Redraw this motif' }).click()
  await page.getByRole('button', { name: 'More stitches' }).click()
  await page.getByRole('button', { name: 'Clear' }).click()
  const cells = page.getByRole('gridcell')
  await expect(cells).toHaveCount(10)
  await cells.first().scrollIntoViewIfNeeded()
  const from = await cells.nth(0).boundingBox()
  const to = await cells.nth(2).boundingBox()
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2)
  await page.mouse.down()
  await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 12 })
  await page.mouse.up()
  await expect(page.getByRole('gridcell', { name: /pattern$/ })).toHaveCount(3)
  await check(page, 'chart editor')
  await page.getByRole('button', { name: 'Undo' }).click()
  await expect(page.getByRole('gridcell', { name: /pattern$/ })).toHaveCount(0)
  await page.getByRole('button', { name: 'Redo' }).click()

  // The canvas is really painted: the middle of a band is not transparent.
  const alpha = await page.locator('.yoke-canvas').evaluate((c) => c.getContext('2d').getImageData(c.width / 2, c.height * 0.1, 1, 1).data[3])
  expect(alpha).toBe(255)
  await page.getByRole('radio', { name: 'On the jumper' }).check()

  // Somebody else opens the link and sees the same yoke.
  const friend = await context.newPage()
  await friend.goto(page.url())
  await expect(friend.getByRole('button', { name: /1. Your own/ })).toBeVisible()
  await friend.close()

  await page.getByRole('button', { name: 'Add kit to basket' }).click()
  await expect(page.getByText('Kit added to your basket.')).toBeVisible()
  await page.getByRole('link', { name: /^Basket/ }).click()
  await expect(page.getByRole('heading', { name: 'Your yoke, kit and pattern' })).toBeVisible()
  await page.reload()

  await page.getByRole('button', { name: 'Place order (demo)' }).click()
  await expect(page.getByRole('alert')).toBeFocused()
  await check(page, 'order errors')
  await page.getByRole('link', { name: 'Enter your name' }).click()
  await expect(page.getByLabel('Name')).toBeFocused()
  await page.getByLabel('Name').fill('Ada')
  await page.getByLabel('Email').fill('ada@example.com')
  await page.getByRole('radio', { name: /Collect/ }).check()
  await page.getByRole('button', { name: 'Place order (demo)' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('That would be on its way')
  await expect(page.getByRole('heading', { level: 1 })).toBeFocused()
  await expect(page.getByRole('link', { name: /^Basket/ })).toContainText('0')
})

test('take a swatch to the designer', async ({ page }) => {
  await page.goto('/#/tension')
  await page.getByLabel('Stitches in that width').fill('24')
  await page.getByLabel('Rounds in the same height').fill('30')
  await page.getByRole('link', { name: 'Design at this tension' }).click()
  await expect(page.getByLabel(/Stitches in 10 cm/)).toHaveValue('24')
  await expect(page.getByLabel(/Rounds in 10 cm/)).toHaveValue('30')
})
