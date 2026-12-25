import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { mazeOn } from '../src/maze/day.js'
import { ENTRANCE } from '../src/maze/geometry.js'
import { advance, arrowsAt, encodeWalk } from '../src/maze/walk.js'

const SUNDAY = '2026-12-27'
const PAGES = ['/', '/walk', `/walk?date=${SUNDAY}&walk=${encodeWalk(mazeOn(SUNDAY).route)}`, '/hedge', '/visit', '/book', '/book?date=2027-01-02&time=10:00&children=3', '/nowhere']

test.beforeEach(({ page }) => page.clock.setFixedTime(new Date(`${SUNDAY}T09:00:00Z`)))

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

test('nothing overflows on the smallest phones', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 })
  for (const path of PAGES) {
    await page.goto(path)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
  }
})

test('the maze can be walked to the mound with the arrow keys alone', async ({ page }) => {
  const maze = mazeOn(SUNDAY)
  await page.goto(`/walk?date=${SUNDAY}`)
  await page.getByRole('application').focus()
  let path = [ENTRANCE]
  while (path.length < maze.route.length) {
    const next = maze.route[path.length]
    const [arrow] = Object.entries(arrowsAt(maze.ways, path.at(-1))).find(([, cell]) => cell === next)
    await page.keyboard.press(`Arrow${arrow[0].toUpperCase()}${arrow.slice(1)}`)
    path = advance(maze.ways, path, next, true)
  }
  await expect(page.getByRole('heading', { name: 'You found the mound' })).toBeVisible()
  await expect(page.getByText('Not one step wasted.')).toBeVisible()
})

test('a day can be chosen on the front page and booked', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: /Sat 2 Jan/ }).click()
  await page.getByRole('link', { name: /^Book Saturday/ }).click()
  await page.getByRole('radio', { name: /10:30/ }).check()
  await page.getByRole('button', { name: 'Book this day' }).click()
  await expect(page.getByRole('alert')).toBeFocused()
  await page.getByLabel('Name').fill('Ada Byron')
  await page.getByLabel('Email').fill('ada@example.com')
  await page.getByRole('button', { name: 'Book this day' }).click()
  await expect(page.getByRole('heading', { name: 'See you at the gate' })).toBeVisible()
  await expect(page.getByText(/YEW-[A-Z]{5}/)).toBeVisible()
})

test('back and forward move between pages, and the theme is remembered', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light' })
  await page.goto('/')
  await page.getByRole('button', { name: 'Lantern light' }).click()
  await page.getByRole('link', { name: 'Visit', exact: true }).click()
  await expect(page).toHaveURL(/visit/)
  await page.goBack()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('The hedges stay put')
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
})
