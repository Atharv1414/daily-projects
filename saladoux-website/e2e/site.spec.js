import AxeBuilder from '@axe-core/playwright'
import { buildBowl, expect, fillDetails, refresh, signIn, test } from './test.js'

const PAGES = ['/', '/menu', '/menu?diet=vegan', '/order', '/checkout', '/visit', '/policies', '/for-saladoux', '/staff']

/** Fails the test on any script error, including the server and browser disagreeing about a page. */
test.beforeEach(async ({ page }) => {
  page.on('pageerror', (e) => { throw e })
  await page.emulateMedia({ reducedMotion: 'reduce' })
})

async function check(page, name, { skip = [] } = {}) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${name} scrolls sideways`).toBeLessThanOrEqual(0)
  const { violations } = await new AxeBuilder({ page }).disableRules(skip).analyze()
  expect(violations.map((v) => `${name} ${v.id}: ${v.nodes[0].html.slice(0, 200)}`)).toEqual([])
}

/** An order for one small bowl, as the checkout page would send it. */
async function anOrder(page, time) {
  const { menu } = await (await page.request.get('/api/shop')).json()
  const { price } = menu.find((i) => i.id === 'small')
  return {
    requestId: crypto.randomUUID(), date: '2027-01-05', time, name: 'Priya Shah', email: 'priya@example.com', phone: '07700 900456',
    items: [{ key: 'b1', qty: 1, bowl: { size: 'small', salads: ['sumac-tomatoes', 'peas-beans'], toppings: [] } }], total: price, allergens: null,
  }
}

async function staffScreen(context) {
  const staff = await context.newPage()
  await signIn(staff)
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
  await expect(page.locator('noscript p')).toBeVisible() // says how to order instead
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
  for (const field of ['Name', 'Email', 'Phone']) await expect(page.getByLabel(field)).toHaveAttribute('aria-invalid', 'true')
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
  expect(await page.evaluate(() => sessionStorage.length), 'name and phone number left behind').toBe(0)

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

  await page.getByRole('link', { name: 'See the email' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Thanks, Priya. We’ve got your order')
  await expect(page.getByText('Total paid')).toBeVisible()
  await check(page, 'order email', { skip: ['landmark-one-main', 'region'] }) // rules for websites, not emails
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
  await refresh(page)
  await expect(page.getByText(/refunded £8 to your card/)).toBeVisible()

  await staff.getByRole('checkbox', { name: /Taking online orders/ }).uncheck()
  await page.goto('/order')
  await expect(page.getByText('Online orders are paused at the moment.')).toBeVisible()
  await expect(page.getByRole('button', { name: /Add to order/ })).toBeDisabled()
  await staff.getByRole('checkbox', { name: /Taking online orders/ }).check()
  await expect(staff.getByText('Starts again by itself tomorrow')).toHaveCount(0)
})

test('a price that changes while someone is ordering is shown to them before they pay', async ({ page, context }) => {
  await buildBowl(page)
  await fillDetails(page, '2.15pm')
  const staff = await staffScreen(context)
  const setPrice = (price) => staff.request.patch('/api/staff/menu/small', { data: { price } })
  await setPrice(900)
  await page.getByRole('button', { name: 'Pay £8' }).click()
  await expect(page.getByRole('alert')).toHaveText('A price has just changed, so your order now comes to £9. Check it before you pay.')
  await page.getByRole('button', { name: 'Pay £9' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Pay £9')
  await setPrice(800)
})

test('the café sets its own details, limits and closing days', async ({ page, context }) => {
  const staff = await staffScreen(context)
  await staff.getByRole('button', { name: 'Café' }).click()
  await check(staff, 'staff café')

  await staff.getByLabel('Phone').fill('123')
  await staff.getByLabel('Phone').press('Enter')
  await expect(staff.getByText('Enter a UK phone number, like 01392 123456.')).toBeVisible()
  await expect(staff.getByLabel('Phone')).toHaveAttribute('aria-invalid', 'true')
  await check(staff, 'staff café with errors')
  await staff.getByLabel('Phone').fill('01392 123456')
  await staff.getByLabel('Phone').press('Enter')
  await expect(staff.getByRole('status').filter({ hasText: 'Saved' })).toBeVisible()

  await staff.getByLabel('First day').fill('2027-01-08')
  await staff.getByLabel('Why').fill('Staff training')
  await staff.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(staff.getByRole('listitem').filter({ hasText: 'Staff training' })).toContainText('Friday 8 January')
  await page.goto('/visit')
  await expect(page.getByText('Closed Friday 8 January (Staff training)')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Call 07700 900123' })).toBeVisible() // the demo keeps its made-up number
  await staff.getByRole('button', { name: 'Remove Friday 8 January' }).click()
  await expect(staff.getByText('None coming up.')).toBeVisible()
})

test('the kitchen hears about new orders on any tab, and is told when it could miss one', async ({ page, context }) => {
  await context.addInitScript(() => {
    window.notes = 0
    const { createOscillator } = AudioContext.prototype
    AudioContext.prototype.createOscillator = function count() {
      window.notes += 1
      return createOscillator.call(this)
    }
    if (navigator.wakeLock) navigator.wakeLock.request = () => new Promise(() => {}) // keeping the screen on must not hold up the sound
  })
  const staff = await staffScreen(context)
  const notes = () => staff.evaluate(() => window.notes)
  await staff.getByRole('button', { name: 'Test the sound' }).click()
  await expect.poll(notes).toBe(4)
  await staff.getByRole('button', { name: 'Counter' }).click()

  const { token } = await (await page.request.post('/api/orders', { data: await anOrder(page, '11:45') })).json()
  await page.request.post(`/api/orders/${token}/demo-payment`, { data: {} })
  await expect.poll(notes, { timeout: 12_000 }).toBe(8)
  await expect(staff.getByRole('button', { name: /Orders \d+ to start/ })).toBeVisible()

  await context.setOffline(true)
  await expect(staff.getByText('Can’t reach the website')).toBeVisible({ timeout: 12_000 })
  await context.setOffline(false)
  await expect(staff.getByText('Can’t reach the website')).toHaveCount(0, { timeout: 12_000 })
})

test('a problem with an order stays on the kitchen’s screen until someone has read it', async ({ page, context }) => {
  const staff = await staffScreen(context)
  const { token } = await (await page.request.post('/api/orders', { data: await anOrder(page, '14:45') })).json()
  await page.request.post(`/api/orders/${token}/demo-payment`, { data: {} })
  await refresh(staff)
  const ticket = staff.getByRole('region', { name: '2.45pm', exact: true }).getByRole('listitem').first()
  await staff.route('**/status', (route) => route.fulfill({ status: 502, json: { error: 'The refund did not go through, so the order has not been cancelled.' } }))
  await ticket.getByRole('button', { name: /^Cancel/ }).click()
  await ticket.getByRole('button', { name: 'Refund and cancel' }).click()
  const problem = staff.getByText('The refund did not go through')
  await expect(problem).toBeVisible()
  await Promise.all([staff.waitForResponse('**/board**'), refresh(staff)]) // the next update must not hide it
  await expect(problem).toBeVisible()
  await staff.getByRole('button', { name: 'OK' }).click()
  await expect(problem).toHaveCount(0)
})

test('a page that crashes says so and offers a way back', async ({ page }) => {
  page.removeAllListeners('pageerror')
  await page.goto('/menu')
  await page.route('**/api/shop', (route) => route.fulfill({ json: { menu: null } }))
  const reported = page.waitForRequest('**/api/problem')
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Something went wrong')
  expect((await reported).postDataJSON()).toMatchObject({ where: '/menu', what: expect.stringContaining('/assets/') })
  await page.unrouteAll()
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Menu')
})
