import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const LOOSE = 'l=nearly'
const PAGES = ['/#/', '/#/bench', '/#/bench?l=Good~3type|by~3hand', `/#/proof?${LOOSE}`, '/#/practice', '/#/practice?drill=flip', '/#/classes', '/#/classes?when=evening&level=set', '/#/book?class=first-forme', '/#/visit', '/#/missing']

async function menu(page) {
  const button = page.getByRole('button', { name: 'Menu' })
  if (await button.isVisible()) await button.click()
}
async function clean(page, where) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), where).toBeLessThanOrEqual(0)
  const axe = await new AxeBuilder({ page }).analyze()
  expect(axe.violations.map((v) => `${where} ${v.id}: ${v.nodes[0].html}`)).toEqual([])
}

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    for (const path of PAGES) {
      await page.goto(path)
      await expect(page.locator('h1').first()).toBeVisible()
      await clean(page, path)
    }
    expect(errors).toEqual([])
  })
}

test('set two lines, drop them, put it right and pull a two-colour proof', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await menu(page)
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'The bench' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toBeFocused()

  await page.getByRole('textbox').focus()
  await page.keyboard.type('Mind your')
  await page.keyboard.press('Enter')
  for (const box of ['p', "'", 's']) await page.getByRole('button', { name: new RegExp(`^${box} ?,.* left$`) }).click()

  await page.getByRole('button', { name: 'Lift it out' }).click()
  await expect(page.getByRole('status')).toContainText('Line 1 was')
  await expect(page.locator('.is-pied')).toHaveCount(9)
  await clean(page, 'spilled type')
  await page.getByRole('button', { name: 'Pick it all up' }).click()

  await page.getByRole('button', { name: 'between words' }).click()
  await page.getByRole('button', { name: /^Line 2/ }).click()
  await page.getByRole('button', { name: 'both ends' }).click()
  await page.getByRole('button', { name: 'Lift it out' }).click()

  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Your proof')
  await expect(page.getByRole('img', { name: "Your print: Mind your / p's" })).toBeVisible()
  await page.getByLabel('Post red').first().check()
  await page.getByLabel('Star').check()
  await expect(page).toHaveURL(/ink=red&orn=star/)
  await clean(page, 'proof')
  await page.reload()
  await expect(page.getByLabel('Star')).toBeChecked()
})

test('Back brings an earlier job back to the stick', async ({ page }) => {
  await page.goto('/#/bench?l=one')
  await page.getByRole('textbox').focus()
  await page.keyboard.type('x')
  await expect(page).toHaveURL(/l=onex/)
  await page.evaluate(() => { location.hash = '#/bench?l=two' })
  await expect(page.getByRole('img', { name: 'Line 1 reads: two' })).toBeVisible()
  await page.goBack()
  await expect(page.getByRole('img', { name: 'Line 1 reads: onex' })).toBeVisible()
})

test('book a class, mistakes first', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/#/classes?when=weekend')
  await page.locator('.course__dates a').first().click()
  await page.getByRole('button', { name: /^Book/ }).click()
  await expect(page.getByRole('alert')).toBeFocused()
  await clean(page, 'booking errors')
  await page.getByRole('link', { name: 'Enter your name' }).click()
  await page.keyboard.type('Bryony Holt')
  await page.getByLabel('Email').fill('bryony@example.co.uk')
  await page.getByLabel(/closed shoes/).check()
  await page.getByRole('button', { name: /^Book/ }).click()
  await expect(page.getByRole('heading', { name: 'That’s your apron' })).toBeFocused()
  await expect(page.getByText(/^Reference QS-/)).toBeVisible()
})

test('finish a drill and keep the score', async ({ page }) => {
  await page.goto('/#/practice?drill=flip')
  const flip = { b: 'p', p: 'b', d: 'q', q: 'd', n: 'u', u: 'n' }
  for (let i = 0; i < 10; i += 1) {
    const looks = (await page.getByRole('img', { name: /It looks like/ }).getAttribute('aria-label')).at(-2)
    await page.getByRole('group', { name: 'Your answer' }).getByRole('button', { name: flip[looks] }).click()
  }
  await expect(page.getByText('That is your best so far.')).toBeVisible()
  expect(await page.evaluate(() => localStorage.getItem('quoin-street-best'))).toContain('"flip":10')
})
