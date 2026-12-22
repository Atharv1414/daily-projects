import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { readConfig } from '../server/config.js'
import { preflight } from '../server/preflight.js'
import { fakeHost, fakeMailServer, fakeStripe } from '../tests/stand-ins.js'
import { buildBowl, expect, fillDetails, refresh, serve, signIn, test } from './test.js'

test.skip(({ isMobile }) => isMobile, 'one rehearsal is enough')

/** The whole launch on one computer: the café settles its list on the demo, the site goes live on the same database, and a customer orders. */
test('from a demo to a live site that takes, emails and refunds an order', async ({ browser }, { workerIndex }) => {
  test.setTimeout(90_000)
  const folder = mkdtempSync(join(tmpdir(), 'saladoux-launch-'))
  const port = 4500 + workerIndex * 2
  const DATABASE = join(folder, 'saladoux.db')
  const secret = 'whsec_rehearsal'
  const mail = await fakeMailServer()
  const stripe = await fakeStripe({ secret, webhook: () => `http://localhost:${port}/api/stripe/webhook`, endpoint: () => `https://localhost:${port + 1}/api/stripe/webhook` })
  const host = await fakeHost({ port: port + 1, to: port, folder })
  const live = {
    DATABASE, SITE_STATUS: 'live', PUBLIC_URL: host.url, STAFF_PASSWORD: 'a password for the real thing', CLIENT_IP_HEADER: 'Fly-Client-IP',
    STRIPE_SECRET_KEY: 'sk_live_rehearsal', STRIPE_WEBHOOK_SECRET: secret, stripe: stripe.options,
    SMTP_URL: mail.url, MAIL_FROM: 'Saladoux <orders@saladoux.test>', ALERT_EMAIL: 'me@example.test',
  }
  let site
  try {
    await test.step('on the demo, the café settles everything it can', async () => {
      site = await serve(port, { DATABASE })
      const context = await browser.newContext({ baseURL: site.url })
      const visitor = await context.newPage()
      await buildBowl(visitor)
      await fillDetails(visitor)
      await visitor.getByRole('button', { name: /^Pay/ }).click()
      await visitor.getByRole('button', { name: 'Pretend to pay' }).click()
      await expect(visitor.getByRole('heading', { level: 1 })).toHaveText(/^Thanks, Priya/)

      const staff = await context.newPage()
      await signIn(staff)
      await staff.getByRole('button', { name: 'Café' }).click()
      await expect(staff.getByRole('heading', { name: '8 of 8 left before the site can go live' })).toBeVisible()
      const save = (group) => staff.getByRole('region', { name: group }).getByRole('button', { name: 'Save' }).click()
      for (const [label, value] of [['Phone', '01392 123456'], ['Email', 'hello@saladoux.test'], ['Business name', 'Paris Street Salads Ltd'], ['Company number', '01234567'], ['Registered office', '27 Paris Street, Exeter EX1 2JB']]) await staff.getByLabel(label).fill(value)
      await save('Your details')
      await staff.getByLabel('Bowls you can make every 15 minutes').fill('4')
      await save('How much you can take')
      await staff.getByRole('button', { name: 'We’ve none planned' }).click()
      await staff.getByRole('button', { name: 'We’ve read them and agree' }).click()
      await expect(staff.getByRole('heading', { name: '4 of 8 left' })).toBeVisible()

      // One dish by hand, and the other 20 the same way without the clicking.
      await staff.getByRole('button', { name: 'Go to Counter' }).first().click()
      await staff.getByRole('button', { name: 'Edit Sumac tomatoes' }).click()
      await staff.getByLabel('Contains none of the 14 allergens').check()
      await staff.getByRole('button', { name: 'Save' }).click()
      await expect(staff.getByRole('listitem').filter({ hasText: 'Sumac tomatoes' })).toContainText('None of the 14 allergens in the ingredients')
      for (const { id, kind, price } of (await (await staff.request.get('/api/staff/menu')).json()).filter((i) => i.id !== 'sumac-tomatoes')) {
        const allergens = id === 'squash-orzo' ? ['cereals containing gluten'] : []
        await staff.request.patch(`/api/staff/menu/${id}`, { data: { ...(price === null ? {} : { price }), ...(kind === 'size' ? {} : { allergens }) } })
      }
      await staff.getByRole('button', { name: 'Café' }).click()
      await expect(staff.getByRole('heading', { name: '2 of 8 left' })).toBeVisible()
      await context.close()
      await site.stop()
    })

    await test.step('it will not go live before Stripe and email are set up', async () => {
      const failure = await serve(port, { ...live, STRIPE_SECRET_KEY: '', SMTP_URL: '' }).then(() => '', (error) => error.message)
      expect(failure).toMatch(/Cannot go live yet:\n- Stripe account: .*\n- Order emails: /)
    })

    site = await serve(port, live)
    const customers = await browser.newContext({ baseURL: host.url, ignoreHTTPSErrors: true })
    const kitchen = await browser.newContext({ baseURL: host.url, ignoreHTTPSErrors: true })
    const page = await customers.newPage()
    const staff = await kitchen.newPage()

    await test.step('the pre-launch check finds nothing to fix, and takes no money', async () => {
      process.env.NODE_TLS_REJECT_UNAUTHORIZED = '0' // the stand-in host signs its own certificate
      const report = await preflight(readConfig({ ...live, NODE_ENV: 'production' }), { stripeOptions: stripe.options })
      expect(report.filter((r) => r.state === 'problem')).toEqual([])
      expect(report.map((r) => r.says)).toEqual(expect.arrayContaining(['Stripe opened and closed a payment page (live key).', 'Stripe’s messages reach the site.', `${host.url} is up.`, 'Everything on the launch list is done.']))
      expect([...stripe.sessions.values()].map((s) => s.status)).toEqual(['expired'])
      await expect.poll(() => mail.inbox.splice(0).map((m) => [...m.to, m.subject.slice(0, 8)])).toEqual([['me@example.test', '[Sample]']])
      stripe.sessions.clear()
    })

    await test.step('the live site is the café’s own, and can be found', async () => {
      const res = await page.goto('/')
      expect(res.headers()).toMatchObject({ 'strict-transport-security': 'max-age=31536000' })
      expect(res.headers()['x-robots-tag']).toBeUndefined()
      await expect(page.getByText('A demo made to show Saladoux')).toHaveCount(0)
      await expect(page.getByRole('contentinfo')).toContainText('© Paris Street Salads Ltd, trading as Saladoux. Registered in England and Wales, company number 01234567.')
      await expect(page.getByRole('contentinfo').getByRole('link', { name: '01392 123456' })).toHaveAttribute('href', 'tel:+441392123456')
      const about = JSON.parse(await page.locator('script[type="application/ld+json"]').textContent())
      expect(about).toMatchObject({ '@type': 'Restaurant', telephone: '01392 123456', url: host.url })
      expect((await page.request.get(about.image)).status()).toBe(200)
      expect(await (await page.request.get('/robots.txt')).text()).toContain(`Sitemap: ${host.url}/sitemap.xml`)
      expect((await page.goto('/for-saladoux')).status()).toBe(404)
      await page.goto('/policies')
      await expect(page.getByRole('main')).toContainText('Paris Street Salads Ltd, trading as Saladoux, 27 Paris Street, Exeter EX1 2JB')
      await expect(page.getByText('A draft for Saladoux')).toHaveCount(0)
    })

    await test.step('the demo’s orders are gone, and its password no longer works', async () => {
      await staff.goto('/staff')
      await staff.getByLabel('Password').fill('only for these tests')
      await staff.getByRole('button', { name: 'Sign in' }).click()
      await expect(staff.getByText('That password is not right.')).toBeVisible()
      await staff.getByLabel('Password').fill(live.STAFF_PASSWORD)
      await staff.getByRole('button', { name: 'Sign in' }).click()
      await expect(staff.getByText('No orders waiting for today.')).toBeVisible()
      const [cookie] = await kitchen.cookies()
      expect(cookie).toMatchObject({ secure: true, httpOnly: true, sameSite: 'Strict' })
    })

    await test.step('a customer turns back from paying once, then pays', async () => {
      await buildBowl(page)
      await expect(page.getByText('Contains cereals containing gluten')).toBeVisible()
      await fillDetails(page)
      await page.getByRole('button', { name: 'Pay £8' }).click()
      await expect(page.getByRole('heading', { name: '£8.00' })).toBeVisible()
      await page.getByRole('link', { name: 'Back' }).click()
      await expect(page.getByText('You haven’t paid, and nothing was charged.')).toBeVisible()
      await page.getByRole('radio', { name: '12.30pm', exact: true }).check()
      await page.getByRole('button', { name: 'Pay £8' }).click()
      await expect(page.getByText('priya@example.com')).toBeVisible()
      await page.getByRole('button', { name: 'Pay' }).click()
      await expect(page.getByRole('heading', { level: 1 })).toHaveText('Thanks, Priya. See you today at 12.30pm')
      await expect(page.getByText('We’ve sent a copy to your email address')).toBeVisible()
      expect([...stripe.sessions.values()].map((s) => [s.status, s.total])).toEqual([['expired', 800], ['complete', 800]])
    })

    await test.step('they get it in writing', async () => {
      await expect.poll(() => mail.inbox.length).toBe(1)
      const [email] = mail.inbox
      expect(email).toMatchObject({ to: ['priya@example.com'], subject: 'Your Saladoux order 1: Tuesday 5 January, 12.30pm' })
      expect(email.text).toContain(`${host.url}/order/${page.url().split('/').at(-1)}`)
      expect(email.text).toContain('Contains cereals containing gluten')
    })

    await test.step('the order is still there after the server restarts', async () => {
      await site.stop()
      site = await serve(port, live)
      await staff.reload()
      await expect(staff.getByRole('listitem').filter({ hasText: 'Priya Shah' })).toContainText('Small bowl')
    })

    await test.step('the café cancels it, and the money goes back', async () => {
      const ticket = staff.getByRole('region', { name: '12.30pm', exact: true }).getByRole('listitem').first()
      await ticket.getByRole('button', { name: /^Cancel/ }).click()
      await ticket.getByRole('button', { name: 'Refund and cancel' }).click()
      await expect(staff.getByRole('button', { name: 'Show 1 finished' })).toBeVisible()
      expect([...stripe.sessions.values()].at(-1).refunded).toBe(true)
      await refresh(page)
      await expect(page.getByText('We’ve refunded £8 to your card.')).toBeVisible()
      await expect.poll(() => mail.inbox.map((m) => m.subject)).toEqual(['Your Saladoux order 1: Tuesday 5 January, 12.30pm', 'Your Saladoux order 1 is cancelled'])
    })
  } finally {
    await site?.stop().catch(() => {})
    for (const s of [mail, stripe, host]) s.close()
    rmSync(folder, { recursive: true })
  }
})
