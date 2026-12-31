import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

/**
 * T080: axe-core on both screens in BOTH themes (ui-contract §8: WCAG 2.1 AA,
 * zero serious, dark AND light). Both locales run as separate projects.
 *
 * The theme is switched the same way the visual suite does it: after the
 * hydration marker, by setting `data-theme` on <html> -- the attribute the
 * layout serves and the only thing the CSS keys on. Analysing before
 * hydration would scan a half-built tree.
 */

const routes = [
  '/app',
  '/app/comparison',
  '/app/comparison?competitor_ids=22222222-2222-2222-2222-222222222222&competitor_ids=33333333-3333-3333-3333-333333333333',
  '/app/competitors',
  '/app/competitors/price-changes?month=2026-12-01',
  '/app/competitors/22222222-2222-2222-2222-222222222222/products',
  '/app/competitors/22222222-2222-2222-2222-222222222222/products/aaaaaaaa-0000-4000-8000-000000000001',
  '/app/competitors/22222222-2222-2222-2222-222222222222/branches',
  '/app/competitors/22222222-2222-2222-2222-222222222222/campaigns'
]
const themes = ['dark', 'light'] as const

for (const route of routes) {
  for (const theme of themes) {
    test.describe(`a11y ${route} ${theme}`, () => {
      test('has no serious or critical accessibility violations', async ({ page }, testInfo) => {
        const locale = testInfo.project.name
        await page.addInitScript((t) => {
          window.localStorage.setItem('theme', t)
        }, theme)
        await page.goto(`/${locale}${route}`)

        await page.waitForFunction(
          () => document.documentElement.getAttribute('data-hydrated') === 'true'
        )
        await page.evaluate((t) => {
          document.documentElement.setAttribute('data-theme', t)
        }, theme)
        await expect(page.getByRole('heading', { level: 1 })).toBeVisible()

        const results = await new AxeBuilder({ page }).analyze()

        const serious = results.violations.filter(
          (v) => v.impact === 'serious' || v.impact === 'critical'
        )
        expect(serious, JSON.stringify(serious, null, 2)).toEqual([])
      })
    })
  }
}
