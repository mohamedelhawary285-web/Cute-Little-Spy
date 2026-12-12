import { expect, test } from '@playwright/test'

/**
 * Spec 010 frontend coverage (US9/US10/US14).
 *
 * Runs against a deterministic local mock API (see e2e/mock-api.mjs) and an
 * explicit E2E-only server auth bypass (E2E_AUTH_BYPASS=1 set by Playwright
 * webServer env). This exercises the real signed-in server-rendered screens and
 * KPI tile rendering without touching backend/DB.
 */

const dashboardTileLabels = {
  en: [
    'Competitors tracked',
    'Approved records added in the period',
    'Our price index vs market',
    'Features where we lead',
    'Features where we lag',
    'Our share in the largest segment',
    'Our locations vs competitors',
    'Review queue',
    'Data freshness'
  ],
  ar: [
    'المنافسون المتابعون',
    'السجلات المعتمدة المضافة في الفترة',
    'مؤشر أسعارنا مقابل السوق',
    'الميزات التي نتقدم فيها',
    'الميزات التي نتأخر فيها',
    'حصتنا في أكبر شريحة',
    'مواقعنا مقابل المنافسين',
    'قائمة المراجعة',
    'حداثة البيانات'
  ]
} as const

test.describe('spec 010 analysis screens (signed-in)', () => {
  test('dashboard renders signed-in state with all 9 KPI tiles', async ({ page }, testInfo) => {
    const locale = testInfo.project.name as 'en' | 'ar'
    await page.goto(`/${locale}/app`)

    await expect(page.locator('html')).toHaveAttribute('lang', locale)
    await expect(page.locator('html')).toHaveAttribute('dir', locale === 'ar' ? 'rtl' : 'ltr')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await expect(page.getByText(/sign in|سجّل الدخول/i)).toHaveCount(0)

    for (const label of dashboardTileLabels[locale]) {
      await expect(page.getByText(label, { exact: true })).toBeVisible()
    }

    // 9 KPI tiles total (8 data tiles + review queue affordance + freshness tile).
    const tiles = page.locator('main section[aria-label] a, main section[aria-label] article')
    await expect(tiles).toHaveCount(9)

    // Review queue tile is an affordance with no numeric count.
    await expect(page.getByRole('link', { name: /Review queue|قائمة المراجعة/i })).toBeVisible()
  })

  test('comparison renders signed-in state with filter and figures', async ({ page }, testInfo) => {
    const locale = testInfo.project.name as 'en' | 'ar'
    await page.goto(`/${locale}/app/comparison`)

    await expect(page.locator('html')).toHaveAttribute('lang', locale)
    await expect(page.locator('html')).toHaveAttribute('dir', locale === 'ar' ? 'rtl' : 'ltr')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await expect(page.getByText(/sign in|سجّل الدخول/i)).toHaveCount(0)

    await expect(page.getByRole('button', { name: /Apply|تطبيق/i })).toBeVisible()
    await expect(page.getByRole('heading', { name: /Feature matrix|مصفوفة الميزات/i })).toBeVisible()
    await expect(page.getByRole('heading', { name: /Prices|الأسعار/i })).toBeVisible()
  })

  test('comparison route is directly addressable from locale root', async ({ page }, testInfo) => {
    const locale = testInfo.project.name
    await page.goto(`/${locale}/app/comparison`)
    await expect(page).toHaveURL(new RegExp(`/${locale}/app/comparison`))
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  })
})
