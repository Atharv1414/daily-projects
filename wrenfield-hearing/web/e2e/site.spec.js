import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/', '/listen', '/services', '/clinic', '/book?service=check', '/book?service=fitting', '/visits', '/nowhere']

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    test.setTimeout(90_000)
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    for (const path of PAGES) {
      await page.goto(path)
      await expect(page.locator('h1').first()).toBeVisible()
      if (path.startsWith('/book')) await expect(page.getByRole('radio', { name: /^\d\d:\d\d$/ }).first()).toBeAttached()
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
      const axe = await new AxeBuilder({ page }).analyze()
      expect(axe.violations.map((v) => `${path} ${v.id}: ${v.nodes[0].html}`)).toEqual([])
    }
    expect(errors).toEqual([])
  })
}

test('nothing overflows at 360 pixels', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  for (const path of PAGES) {
    await page.goto(path)
    await expect(page.locator('h1').first()).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
  }
})

test('book a fitting with its follow-up, move it back, and cancel', async ({ page }) => {
  await page.goto('/services')
  await page.getByRole('link', { name: 'Book hearing aid fitting' }).click()
  const time = (group) => page.getByRole('group', { name: group }).locator('.slots__grid label')
  await time('When is the fitting?').nth(1).click()
  await time(/And the follow-up/).first().click()
  await page.getByRole('button', { name: 'Keep this time' }).click()
  await expect(page.getByText(/We are keeping this for you for/)).toBeVisible()
  const axe = await new AxeBuilder({ page }).analyze()
  expect(axe.violations.map((v) => v.id)).toEqual([])
  await page.getByLabel('Your name').fill('Ada Finch')
  await page.getByLabel('Email').fill('ada@example.com')
  await page.getByLabel(/Mobile/).fill('07700 900123')
  await page.getByRole('button', { name: 'Book this visit' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Hearing aid fitting')
  await page.reload() // the visit outlives the page
  await expect(page.getByText('Then your follow-up')).toBeVisible()

  const before = await page.locator('.visit__when').first().textContent()
  await page.getByRole('button', { name: 'Move it' }).click()
  await time('Move it to').first().click()
  await page.getByRole('button', { name: 'Move my visit' }).click()
  await expect(page.getByText('Moved. Your old time is free again.')).toBeVisible()
  expect(await page.locator('.visit__when').first().textContent()).not.toBe(before)
  await page.getByRole('button', { name: 'Cancel it' }).click()
  await page.getByRole('button', { name: 'Yes, cancel' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Cancelled')
})

test('drag a point on the chart and share the result', async ({ page }) => {
  await page.goto('/listen#r=10.10.10.10.10.10&l=10.10.10.10.10.10')
  const point = page.getByRole('slider', { name: 'Right ear, 4 kilohertz' })
  await point.scrollIntoViewIfNeeded()
  const box = await point.boundingBox()
  const [x, y] = [box.x + box.width / 2, box.y + box.height / 2]
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x, y + 90, { steps: 5 })
  await page.mouse.up()
  const level = Number(await point.getAttribute('aria-valuenow'))
  expect(level).toBeGreaterThan(20)
  await page.goto(page.url())
  await expect(point).toHaveAttribute('aria-valuenow', String(level))
})

test('screenshots', async ({ page }, info) => {
  test.skip(!process.env.SCREENSHOTS)
  const shot = async (name, options) => page.screenshot({ path: `../docs/${name}.png`, ...options })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  if (info.project.name === 'phone') {
    await shot('home-phone', { scale: 'css' })
    await page.goto('/listen')
    await shot('listen-phone', { scale: 'css', fullPage: true })
    await page.goto('/services')
    await shot('services-phone', { scale: 'css', fullPage: true })
    return
  }
  await page.setViewportSize({ width: 1440, height: 900 })
  await shot('home', { fullPage: true })
  await page.goto('/clinic')
  await shot('clinic', { fullPage: true })
  await page.goto('/services')
  await shot('services', { fullPage: true })
  await page.goto('/book?service=check')
  await page.locator('.slots__grid label').nth(4).click()
  await shot('book', { fullPage: true })
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.goto('/listen')
  await page.getByRole('button', { name: 'Years of loud work' }).click()
  await shot('listen-dark', { fullPage: true })
})
