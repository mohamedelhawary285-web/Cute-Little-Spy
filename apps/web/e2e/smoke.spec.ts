import { expect, test } from '@playwright/test'

test('the home page renders in the active locale and direction', async ({ page }, testInfo) => {
  const locale = testInfo.project.name
  const direction = locale === 'ar' ? 'rtl' : 'ltr'

  await page.goto(`/${locale}`)

  await expect(page.locator('html')).toHaveAttribute('lang', locale)
  await expect(page.locator('html')).toHaveAttribute('dir', direction)
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
})
