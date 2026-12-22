import AxeBuilder from '@axe-core/playwright'
import { expect, test } from './test.js'

const PAGES = ['/', '/menu', '/menu?diet=vegan', '/order', '/checkout', '/visit', '/policies', '/for-saladoux', '/staff']

/** Fails the test on any script error, including the server and browser disagreeing about a page. */
test.beforeEach(async ({ page }) => {
  page.on('pageerror', (e) => { throw e })
  await page.emulateMedia({ reducedMotion: 'reduce' })
})

async function check(page, name) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${name} scrolls sideways`).toBeLessThanOrEqual(0)
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${name} ${v.id}: ${v.nodes[0].html.slice(0, 200)}`)).toEqual([])
}

async function buildBowl(page) {
  await page.goto('/order?size=small')
  await page.getByRole('checkbox', { name: /Sumac tomatoes/ }).check()
  await page.getByRole('checkbox', { name: /Squash and kale orzo/ }).check()
  await page.getByRole('button', { name: /Add to order/ }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Your order')
}

async function fillDetails(page, time = '12.15pm') {
  await page.getByRole('radio', { name: time, exact: true }).check()
  await page.getByLabel('Name').fill('Priya Shah')
  await page.getByLabel('Phone').fill('07700 900456')
}

async function staffScreen(context) {
  const staff = await context.newPage()
  await staff.goto('/staff')
  await staff.getByLabel('Password').fill('paris-street-demo')
  await staff.getByRole('button', { name: 'Sign in' }).click()
  await expect(staff.getByRole('button', { name: 'Sign out' })).toBeVisible()
  return staff
}

for (const path of [...PAGES, '/nowhere']) {
  test(`${path} is accessible and never scrolls sideways`, async ({ page }) => {
    expect((await page.goto(path)).status()).toBe(path === '/nowhere' ? 404 : 200)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await check(page, path)
  })
}

test('works at 320 pixels wide', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 })
  for (const path of PAGES) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
  }
})

test('the menu can be read without JavaScript', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ javaScriptEnabled: false, baseURL })
  const page = await context.newPage()
  await page.goto('/menu?diet=vegan')
  await expect(page.getByRole('heading', { name: /Sumac tomatoes/ })).toBeVisible()
  await expect(page.getByRole('heading', { name: /Balsamic beetroot/ })).toHaveCount(0)
  await context.close()
})

test('order lunch, pay, and follow it from the kitchen to collection', async ({ page, context }) => {
  await page.goto('/')
  await page.getByRole('link', { name: /Sumac tomatoes/ }).click()
  await expect(page.getByRole('checkbox', { name: /Sumac tomatoes/ })).toBeChecked()

  await page.getByRole('button', { name: /Add to order/ }).click()
  await expect(page.getByRole('status')).toHaveText('Pick 2 more salads to fill your medium bowl.')
  await page.getByRole('checkbox', { name: /Peas and green beans/ }).check()
  await page.getByRole('checkbox', { name: /Cous cous/ }).check()
  await expect(page.getByRole('checkbox', { name: /Balsamic beetroot/ })).toBeDisabled()
  await page.getByRole('button', { name: 'Go up to large for £3.50 more' }).click()
  await page.getByRole('checkbox', { name: /Balsamic beetroot/ }).check()
  await page.getByRole('checkbox', { name: /Paprika roasted sweet potato/ }).check()
  await page.getByRole('checkbox', { name: /Tofu/ }).check()
  await check(page, 'full bowl')
  await page.getByRole('button', { name: /Add to order/ }).click()
  await page.getByRole('button', { name: /Add Coffee/ }).click()

  await page.reload() // the order survives
  await page.getByRole('button', { name: /^Pay/ }).click()
  await expect(page.getByText('Choose a collection time.')).toBeVisible()
  await expect(page.getByLabel('Name')).toHaveAttribute('aria-invalid', 'true')
  await check(page, 'checkout with errors')
  await fillDetails(page)
  await page.getByLabel(/Allergies or notes/).fill('No sesame, please')
  await page.getByRole('button', { name: 'Pay £20.20' }).click() // £14 large + £3 tofu + £3.20 coffee

  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Pay £20.20')
  await check(page, 'demo payment')
  await page.getByRole('button', { name: 'Pretend to pay' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Thanks, Priya. See you today at 12.15pm')
  await expect(page.getByRole('link', { name: /Your order 0 items/ })).toBeVisible()
  await check(page, 'order status')

  const staff = await staffScreen(context)
  const ticket = staff.getByRole('listitem').filter({ hasText: 'No sesame, please' })
  await expect(ticket).toContainText('Large bowl')
  await check(staff, 'staff orders')
  await ticket.getByRole('button', { name: /Start making/ }).click()
  await ticket.getByRole('button', { name: /^Mark ready/ }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('It’s ready. Come and get it', { timeout: 12_000 })
  await ticket.getByRole('button', { name: /^Mark collected/ }).click()
  await expect(staff.getByRole('button', { name: /Show \d+ finished/ })).toBeVisible()
  await staff.getByRole('button', { name: 'Counter' }).click()
  await staff.getByRole('button', { name: 'Edit Tofu' }).click()
  await check(staff, 'staff counter')
})

test('turning back from payment keeps the order and frees the time', async ({ page }) => {
  await buildBowl(page)
  await fillDetails(page, '1pm')
  await page.getByRole('button', { name: /^Pay/ }).click()
  await page.getByRole('button', { name: 'Go back without paying' }).click()
  await expect(page.getByText('You haven’t paid, and nothing was charged.')).toBeVisible()
  await expect(page.getByLabel('Name')).toHaveValue('Priya Shah')
  await expect(page.getByRole('heading', { name: 'Small bowl' })).toBeVisible()
  const { days } = await (await page.request.get('/api/shop')).json()
  expect(days[0].times.find((t) => t.time === '13:00').left).toBe(6)
})

test('someone who paid and lost the page is shown their order, not charged again', async ({ page }) => {
  await buildBowl(page)
  await fillDetails(page, '1.15pm')
  await page.getByRole('button', { name: /^Pay/ }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Pay £8')
  const token = page.url().split('/').at(-1)
  await page.request.post(`/api/orders/${token}/demo-payment`, { data: {} }) // paid, but this tab never hears about it
  await page.goto('/checkout')
  await fillDetails(page, '1.30pm')
  await page.getByRole('button', { name: /^Pay/ }).click()
  await expect(page).toHaveURL(`/order/${token}`)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/See you today at 1.15pm/)
})

test('staff can sell out a salad, cancel with a refund and pause orders', async ({ page, context }) => {
  await buildBowl(page)
  const staff = await staffScreen(context)
  await staff.getByRole('button', { name: 'Counter' }).click()
  const row = staff.getByRole('group', { name: 'Sumac tomatoes', exact: true })
  await row.getByRole('radio', { name: 'Sold out' }).check()
  await page.reload()
  await expect(page.getByText('Sumac tomatoes has sold out. Swap it for something else.')).toBeVisible()
  await row.getByRole('radio', { name: 'On', exact: true }).check()
  await page.reload()

  await fillDetails(page, '2pm')
  await page.getByRole('button', { name: /^Pay/ }).click()
  await page.getByRole('button', { name: 'Pretend to pay' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/See you today at 2pm/)
  await staff.getByRole('button', { name: 'Orders' }).click()
  const ticket = staff.getByRole('region', { name: '2pm', exact: true }).getByRole('listitem').first()
  await ticket.getByRole('button', { name: /^Cancel/ }).click()
  await ticket.getByRole('button', { name: 'Refund and cancel' }).click()
  await expect(page.getByText(/refunded £8 to your card/)).toBeVisible({ timeout: 12_000 })

  await staff.getByRole('checkbox', { name: 'Taking online orders' }).uncheck()
  await page.goto('/order')
  await expect(page.getByText('Online orders are paused at the moment.')).toBeVisible()
  await expect(page.getByRole('button', { name: /Add to order/ })).toBeDisabled()
  await staff.getByRole('checkbox', { name: 'Taking online orders' }).check()
})
