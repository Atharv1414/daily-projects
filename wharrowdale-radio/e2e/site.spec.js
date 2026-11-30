import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const PAGES = ['/', '/?tune=sat-1300', '/schedule', '/schedule?view=week', '/shows', '/shows/folk-roots', '/my-week', '/promises', '/get-involved', '/no-such-page']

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

test('tune the dial, save the show and download its calendar', async ({ page }) => {
  await page.goto('/?tune=tue-1900')
  const dial = page.getByRole('slider', { name: 'Tune through the week' })
  await expect(dial).toHaveAttribute('aria-valuetext', 'Tuesday 19:00, Folk Roots')
  await dial.focus()
  await page.keyboard.press('PageUp')
  await page.keyboard.press('PageUp')
  await expect(dial).toHaveAttribute('aria-valuetext', 'Tuesday 21:00, Jazz at the Co-op')
  await expect(page).toHaveURL(/tune=tue-2100/)

  await page.getByRole('article').getByRole('link', { name: 'Jazz at the Co-op' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Jazz at the Co-op')
  await page.getByRole('button', { name: 'Add to my week' }).click()
  await expect(page.getByRole('button', { name: 'In my week' })).toBeVisible()

  await page.goto('/my-week')
  await expect(page.getByText('Jazz at the Co-op').first()).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download calendar (.ics)' }).click()
  const file = await download
  expect(file.suggestedFilename()).toBe('my-week-on-wharrowdale-radio.ics')
  await expect(page.getByRole('status')).toContainText('Downloaded 1 weekly reminders')
})

test('drag the scale to tune', async ({ page, isMobile }) => {
  test.skip(isMobile, 'mouse drag; phones use the same pointer events through touch')
  await page.goto('/?tune=wed-1200')
  const dial = page.getByRole('slider')
  const box = await dial.boundingBox()
  await page.mouse.move(box.x + box.width / 2, box.y + 40)
  await page.mouse.down()
  await page.mouse.move(box.x + box.width / 2 - 112, box.y + 40, { steps: 8 })
  await page.mouse.up()
  await expect(dial).toHaveAttribute('aria-valuetext', 'Wednesday 14:00, Afternoon Loom')
})

test('filter the schedule and share the filtered address', async ({ page }) => {
  await page.goto('/schedule?day=sat')
  await page.getByRole('checkbox', { name: 'Sport' }).check()
  await expect(page).toHaveURL(/genre=sport/)
  await expect(page.locator('.listing__item')).toHaveCount(1)
  await page.reload()
  await expect(page.getByRole('checkbox', { name: 'Sport' })).toBeChecked()
})

test('volunteer form explains problems and then accepts', async ({ page }) => {
  await page.goto('/get-involved')
  await page.getByRole('button', { name: 'Send my details' }).click()
  await expect(page.getByRole('alert')).toBeFocused()
  await page.getByLabel('Your name').fill('Kit Ellison')
  await page.getByLabel('Email address').fill('kit@example.co.uk')
  await page.getByLabel('Postcode').fill('HX7 8AB')
  await page.getByLabel('Date of birth').fill('2001-03-04')
  await page.getByRole('checkbox', { name: 'Presenting' }).check()
  await page.getByRole('checkbox', { name: 'Weekends' }).check()
  await page.getByRole('checkbox', { name: /Keep my details/ }).check()
  await page.getByRole('button', { name: 'Send my details' }).click()
  await expect(page.getByRole('heading', { name: 'Thanks, Kit' })).toBeVisible()
})

test('menu works on small screens', async ({ page, isMobile }) => {
  test.skip(!isMobile, 'phone only')
  await page.goto('/')
  await page.getByRole('button', { name: 'Menu' }).click()
  await page.getByRole('link', { name: 'Our promises' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('What we promise')
})
