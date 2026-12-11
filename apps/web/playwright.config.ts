import { defineConfig, devices } from '@playwright/test'

const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? 'http://localhost:3000'

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 2 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  use: {
    baseURL,
    trace: 'on-first-retry'
  },
  // `pnpm build` must have run before this: the tests run against the
  // production server, not the development one.
  webServer: {
    command: 'pnpm start',
    url: `${baseURL}/en`,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000
  },
  // Every story runs in both locales: English left-to-right and Arabic
  // right-to-left (constitution Principle IV).
  projects: [
    { name: 'en', use: { ...devices['Desktop Chrome'], locale: 'en-GB' } },
    { name: 'ar', use: { ...devices['Desktop Chrome'], locale: 'ar-SA' } }
  ]
})
