import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'

// Responses recorded from the real API, so the site is exercised against what the API returns.
const contract = JSON.parse(readFileSync(new URL('../../contract/examples.json', import.meta.url), 'utf8'))
const WHO = {
  [contract.cards.member]: contract.me,
  [contract.cards.librarian]: contract.librarian_me,
}
const PAGES = ['/', '/seeds', '/seeds?risk=1&sow=5', '/seeds?q=pineapple', '/seeds/magpie-nell', '/seeds/storm-collar', '/saving', '/borrow', '/card', '/nowhere']

test.beforeEach(async ({ page }) => {
  await page.route('**/api/**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname.replace(/^\/api/, '')
    if (contract.examples[path]) return route.fulfill({ json: contract.examples[path] })
    const who = WHO[request.headers().authorization?.replace('Bearer ', '')]
    const error = (status, message) => route.fulfill({ status, json: { error: { code: 'error', message, details: [] } } })
    if (path.startsWith('/varieties')) return error(404, 'We do not have that variety.')
    if (!who) return error(401, 'We do not recognise that card number.')
    if (path === '/me') return route.fulfill({ json: who })
    if (path === '/desk/waiting') return route.fulfill({ json: contract.waiting })
    if (path === '/loans') return route.fulfill({ status: 201, json: contract.loan.response })
    if (path.endsWith('/returns')) return route.fulfill({ status: 201, json: contract.return_true.response })
    return error(404, 'not recorded')
  })
})

async function useCard(page, card) {
  await page.getByLabel('Library card number').fill(card)
  await page.getByRole('button', { name: 'Use this card' }).click()
}

async function audit(page, label) {
  await expect(page.locator('.loading')).toHaveCount(0)
  await expect(page.locator('h1')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), label).toBeLessThanOrEqual(0)
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${label} ${v.id}: ${v.nodes[0].html} ${v.nodes[0].failureSummary}`)).toEqual([])
}

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    test.slow()
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    for (const path of PAGES) {
      await page.goto(path)
      await audit(page, path)
    }
    await page.goto('/card')
    await useCard(page, contract.cards.member)
    await page.getByRole('button', { name: 'Return seed of Painted Drum' }).click()
    await page.getByRole('button', { name: 'Record this harvest' }).click()
    await audit(page, 'return form with errors')
    await page.getByRole('button', { name: 'Put this card away' }).click()
    await useCard(page, contract.cards.librarian)
    await expect(page.getByRole('heading', { name: 'Waiting at the desk' })).toBeVisible()
    await audit(page, 'desk')
    expect(errors).toEqual([])
  })
}

test('nothing is cut off at 360 pixels', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  for (const path of PAGES) {
    await page.goto(path)
    await expect(page.locator('.loading')).toHaveCount(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth), path).toBeLessThanOrEqual(360)
  }
})

test('choose a seed, borrow it and follow it back', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: 'Choose your seed' }).click()
  await expect(page).toHaveURL(/\/seeds$/)
  await page.getByRole('button', { name: /^Pea \d/ }).click()
  await expect(page).toHaveURL(/crop=Pea/)
  await page.getByRole('button', { name: 'Borrow a packet of Captain Teal' }).click()
  await page.goto('/seeds/lamplighter')
  await page.getByRole('button', { name: 'Borrow a packet of Lamplighter' }).click()
  await page.getByRole('link', { name: 'Basket 2' }).click()
  await useCard(page, contract.cards.member)
  await page.getByRole('button', { name: 'Borrow 2 packets' }).click()
  await expect(page.getByRole('heading', { name: 'Your packets are set aside' })).toBeVisible()
  const line = contract.loan.response.loan.lines[0]
  await page.getByRole('link', { name: line.name }).click()
  await expect(page).toHaveURL(new RegExp(`batch=${line.batch}`))
  await expect(page.locator('.tree__story')).toContainText(line.batch)
})

test('bring seed back', async ({ page }) => {
  await page.goto('/card')
  await useCard(page, contract.cards.member)
  await page.getByRole('button', { name: 'Return seed of Magpie Nell' }).click()
  await page.getByLabel('Packets of seed').fill('6')
  await page.getByLabel('Plants the seed came from').fill('8')
  await page.getByLabel('No, not that I know of').check()
  await expect(page.getByText('This seed should come true.')).toBeVisible()
  await page.getByRole('button', { name: 'Record this harvest' }).click()
  await expect(page.getByText('Thank you.')).toBeVisible()
})

test('the family tree works from the keyboard', async ({ page }) => {
  await page.goto('/seeds/magpie-nell')
  await page.getByRole('button', { name: /^2009/ }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByText('This is where it all began.')).toBeVisible()
})

// `SCREENSHOTS=1 npx playwright test -g screenshots --project desktop` refreshes docs/*.png.
test('screenshots for the README', async ({ page }) => {
  test.skip(!process.env.SCREENSHOTS, 'only when refreshing the README images')
  const out = process.env.SCREENSHOTS === '1' ? '../docs' : process.env.SCREENSHOTS
  const shot = async (name, path, { scheme = 'light', width = 1280, height = 900, full = false } = {}) => {
    await page.setViewportSize({ width, height })
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    await page.goto(path)
    await expect(page.locator('.loading')).toHaveCount(0)
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({ path: `${out}/${name}.png`, fullPage: full })
  }
  await shot('home', '/', { full: out !== '../docs' })
  await shot('family', '/seeds/magpie-nell', { full: true })
  await shot('phone-dark', '/seeds/painted-drum', { scheme: 'dark', width: 390, height: 844, full: out !== '../docs' })
  if (out === '../docs') return
  await shot('seeds', '/seeds')
  await shot('seeds-dark', '/seeds?risk=1', { scheme: 'dark' })
  await shot('home-phone', '/', { width: 390, height: 844, full: true })
  await shot('saving', '/saving', { full: true })
  await shot('card', '/card')
  await useCard(page, contract.cards.member)
  await page.getByRole('button', { name: 'Return seed of Painted Drum' }).click()
  await page.screenshot({ path: `${out}/card.png`, fullPage: true })
})
