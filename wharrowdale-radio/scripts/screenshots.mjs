// Captures README screenshots from a running preview server: node scripts/screenshots.mjs [baseUrl] [outDir]
import { chromium } from '@playwright/test'

const base = process.argv[2] ?? 'http://localhost:4173'
const out = process.argv[3] ?? 'docs'
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || undefined })

async function shot(path, file, { width = 1280, height = 900, scheme = 'light', mobile = false, full = false, before } = {}) {
  const page = await browser.newPage({ viewport: { width, height }, colorScheme: scheme, isMobile: mobile, deviceScaleFactor: mobile ? 2 : 1 })
  await page.goto(base + path)
  await page.waitForLoadState('networkidle')
  if (before) await before(page)
  await page.waitForTimeout(400)
  await page.screenshot({ path: `${out}/${file}`, fullPage: full, type: 'jpeg', quality: 78 })
  await page.close()
}

await shot('/?tune=thu-1930', 'home.jpg')
await shot('/schedule?day=sat', 'schedule-dark.jpg', { scheme: 'dark' })
await shot('/shows/folk-roots', 'show-phone.jpg', { width: 390, height: 844, mobile: true })
if (process.env.ALL) {
  await shot('/promises', 'x-promises.jpg', { full: true })
  await shot('/schedule?view=week', 'x-week.jpg', { full: true })
  await shot('/get-involved', 'x-form.jpg', { full: true, before: (p) => p.getByRole('button', { name: 'Send my details' }).click() })
  await shot('/', 'x-home-phone-dark.jpg', { width: 360, height: 800, mobile: true, scheme: 'dark', full: true })
  await shot('/shows', 'x-shows.jpg', { full: true })
  await shot('/my-week', 'x-myweek.jpg')
}
await browser.close()
