import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const routes = ['/app', '/app/comparison']

for (const route of routes) {
  test.describe(`a11y ${route}`, () => {
    test('has no serious accessibility violations', async ({ page }, testInfo) => {
      const locale = testInfo.project.name
      await page.goto(`/${locale}${route}`)

      const results = await new AxeBuilder({ page })
        // color-contrast can be noisy against placeholder/theme tokens in scaffold state;
        // serious/critical structural issues are still enforced.
        .disableRules(['color-contrast'])
        .analyze()

      const serious = results.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical')
      expect(serious, JSON.stringify(serious, null, 2)).toEqual([])
    })
  })
}
