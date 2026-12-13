import { expect, test } from '@playwright/test'

const routes = [
  { name: 'dashboard', path: '/app' },
  { name: 'comparison', path: '/app/comparison' }
]

const themes = ['dark', 'light'] as const

for (const route of routes) {
  for (const theme of themes) {
    test(`visual ${route.name} ${theme} matches baseline`, async ({ page }, testInfo) => {
      const locale = testInfo.project.name
      await page.addInitScript((t) => {
        window.localStorage.setItem('theme', t)
      }, theme)
      await page.goto(`/${locale}${route.path}`)
      await page.evaluate((t) => {
        document.documentElement.setAttribute('data-theme', t)
      }, theme)

      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()

      const hasOverflow = await page.evaluate(() => {
        const el = document.documentElement
        return el.scrollWidth - el.clientWidth > 2
      })
      expect(hasOverflow).toBe(false)

      await expect(page).toHaveScreenshot(`${route.name}-${locale}-${theme}.png`, {
        fullPage: true,
        animations: 'disabled',
        maxDiffPixelRatio: 0.02,
        // Headroom, not a retry in disguise. e2e/global-setup.ts removes the
        // cold compile that caused this to flake, but these are FULL-PAGE
        // shots of data-dense pages taken by six workers at once, and this
        // assertion retries against the baseline only until its budget runs
        // out. At the 5s default the worst `en` case measured 6.2s cold and
        // 4.3s warm -- succeeding on nearly its last retry, which is why it
        // failed intermittently rather than consistently. A genuinely wrong
        // screenshot still fails on every retry and reports in the same run,
        // so this buys stability without buying silence.
        timeout: 15_000
      })
    })
  }
}
