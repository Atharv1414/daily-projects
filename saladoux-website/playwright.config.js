import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: 'e2e',
  timeout: 30_000,
  fullyParallel: true,
  retries: process.env.CI ? 1 : 0,
  workers: process.env.CI ? 2 : 4,
  use: { channel: process.env.PW_CHANNEL, trace: 'retain-on-failure', actionTimeout: 5000 },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] } },
    { name: 'phone', use: { ...devices['Pixel 7'] } },
    // Safari's engine and Firefox: npx playwright install webkit firefox && E2E_BROWSERS=all npm run e2e
    ...(process.env.E2E_BROWSERS === 'all'
      ? [
          { name: 'iphone', use: { ...devices['iPhone 15'] } },
          { name: 'ipad', use: { ...devices['iPad (gen 7)'] } },
          { name: 'firefox', use: { ...devices['Desktop Firefox'] } },
        ]
      : []),
  ],
})
