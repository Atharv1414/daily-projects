import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { makeAnswer } from '../tests/answer.js'

// Responses recorded from the real API, replayed through the same fake the unit tests use.
const contract = JSON.parse(readFileSync(new URL('../../contract/examples.json', import.meta.url), 'utf8'))
const answer = makeAnswer(contract)
const OPENING = Array.from({ length: 20 }, () => 'The river ran grey and slow past the boatyard, and nobody looked.').join(' ')

test.beforeEach(async ({ page }) => {
  await page.route('**/api/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname.replace(/^\/api/, '') + url.search
    const body = request.postData() ? JSON.parse(request.postData()) : undefined
    const token = request.headers().authorization?.replace('Bearer ', '')
    const [status, json] = answer(path, { method: request.method(), body, token })
    if (status === 204) return route.fulfill({ status })
    return route.fulfill({ status, json })
  })
})

async function audit(page, label) {
  await expect(page.locator('h1').first()).toBeVisible()
  await expect(page.locator('.loading')).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), label).toBeLessThanOrEqual(0)
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${label} ${v.id}: ${v.nodes[0].html} ${v.nodes[0].failureSummary}`)).toEqual([])
}

const PUBLIC = ['/', '/submit', '/submit?step=pages', '/status', '/read', '/desk', '/nowhere']

for (const scheme of ['light', 'dark']) {
  test(`every page is accessible and never scrolls sideways: ${scheme}`, async ({ page }) => {
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' })
    for (const path of PUBLIC) {
      await page.goto(path)
      await audit(page, `${scheme} ${path}`)
    }
    // Signed-in views.
    await page.goto('/status')
    await page.getByLabel('Reference').fill(contract.status_demo.ref)
    await page.getByLabel('Private token').fill(contract.status_demo.token)
    await page.getByRole('button', { name: 'Show its status' }).click()
    await expect(page.getByRole('heading', { name: contract.status.title })).toBeVisible()
    await audit(page, `${scheme} status result`)

    await page.goto('/read')
    await page.getByLabel('Your token').fill(contract.tokens.reader)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await page.getByRole('button', { name: 'Claim the next manuscript' }).click()
    await expect(page.getByRole('heading', { name: contract.claim.manuscript.title })).toBeVisible()
    await audit(page, `${scheme} reading`)

    await page.evaluate((t) => window.sessionStorage.setItem('saltmarsh.token', t), contract.tokens.editor)
    await page.goto('/desk')
    await expect(page.getByRole('heading', { name: 'Reader calibration' })).toBeVisible()
    await page.getByRole('button', { name: /^Reads/ }).first().click()
    await audit(page, `${scheme} desk`)
    expect(errors).toEqual([])
  })
}

test('an author sends a submission end to end and checks it', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: 'Start a submission' }).click()
  await page.getByLabel('Title').fill('The Long Wall')
  await page.getByRole('radio', { name: 'Literary fiction' }).check()
  await page.getByLabel(/Length of the finished book/).fill('84000')
  await page.getByLabel('Pitch').fill(contract.submission.request.pitch)
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page).toHaveURL(/step=pages/)
  await page.getByLabel('Your opening pages').fill(OPENING)
  await expect(page.getByText('240 words', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByLabel('Your name').fill('Morwenna Hale')
  await page.getByLabel('Email').fill('morwenna@example.com')
  await page.getByLabel(/my own work/).check()
  await page.getByRole('button', { name: 'Send my submission' }).click()
  await expect(page.getByRole('heading', { name: /Your pages are with us/ })).toBeVisible()
  await expect(page.getByText(contract.submission.response.ref)).toBeVisible()
  await audit(page, 'sent')
})

test('a reader scores a manuscript and an editor requests one', async ({ page }) => {
  await page.goto('/read')
  await page.getByLabel('Your token').fill(contract.tokens.reader)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByRole('button', { name: 'Claim the next manuscript' }).click()
  for (const key of ['voice', 'premise', 'prose', 'fit']) {
    await page.getByRole('group', { name: new RegExp(key, 'i') }).getByRole('radio', { name: /^4/ }).check()
  }
  await page.getByRole('button', { name: 'Send my scores' }).click()
  await expect(page.getByRole('status')).toContainText('are in')

  await page.getByRole('button', { name: 'Sign out' }).click()
  await page.goto('/desk')
  await page.getByLabel('Your token').fill(contract.tokens.editor)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByRole('button', { name: /^Reads/ }).first().click()
  await page.getByRole('button', { name: 'Request the full manuscript' }).click()
  await expect(page.getByRole('status')).toContainText('full manuscript requested')
})

test('screenshots', async ({ page }, info) => {
  test.skip(!process.env.SCREENSHOTS, 'only when asked')
  const dir = new URL('../../docs/', import.meta.url).pathname
  await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'light' })
  await page.goto('/')
  await expect(page.locator('.gauge')).toBeVisible()
  await page.screenshot({ path: `${dir}home.png` })
  await page.goto('/read')
  await page.getByLabel('Your token').fill(contract.tokens.reader)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByRole('button', { name: 'Claim the next manuscript' }).click()
  await expect(page.locator('.manuscript')).toBeVisible()
  await page.screenshot({ path: `${dir}reading.png` })
  await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'dark' })
  await page.evaluate((t) => window.sessionStorage.setItem('saltmarsh.token', t), contract.tokens.editor)
  await page.goto('/desk')
  await expect(page.getByRole('heading', { name: 'Reader calibration' })).toBeVisible()
  await page.screenshot({ path: `${dir}desk-dark.png` })
  info.annotations.push({ type: 'saved', description: dir })
})
