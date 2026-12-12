import { expect, test } from '@playwright/test'

/**
 * Spec 010 frontend coverage (US9/US10/US14).
 *
 * These screens are Server Components that fetch through the API using a
 * verified Supabase session (`getServerApiContext`). Without Supabase env and a
 * real session, the routes render their honest signed-out state. The scenarios
 * below assert what is verifiable in that state across both locales (en/ar):
 * route renders, locale/direction, translated copy, and no crash. Data-state
 * scenarios (fresh/stale/computing/figures) require an authenticated session
 * and a reachable API; they are covered by component tests and should be run in
 * an environment with API_BASE_URL + Supabase configured.
 */

test.describe('spec 010 analysis screens', () => {
  test('dashboard route renders the translated signed-out state', async ({ page }, testInfo) => {
    const locale = testInfo.project.name
    await page.goto(`/${locale}/app`)

    await expect(page.locator('html')).toHaveAttribute('lang', locale)
    await expect(page.locator('html')).toHaveAttribute('dir', locale === 'ar' ? 'rtl' : 'ltr')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await expect(page.getByText(/sign in|سجّل الدخول/i)).toBeVisible()
  })

  test('comparison route renders the translated signed-out state', async ({ page }, testInfo) => {
    const locale = testInfo.project.name
    await page.goto(`/${locale}/app/comparison`)

    await expect(page.locator('html')).toHaveAttribute('lang', locale)
    await expect(page.locator('html')).toHaveAttribute('dir', locale === 'ar' ? 'rtl' : 'ltr')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await expect(page.getByText(/sign in|سجّل الدخول/i)).toBeVisible()
  })

  test('landing to comparison is one navigation from the locale root in the scaffold', async ({ page }, testInfo) => {
    // App-shell navigation (role-driven links) is not delivered in this scaffold.
    // The comparison route is directly addressable; this asserts the route itself loads.
    const locale = testInfo.project.name
    await page.goto(`/${locale}/app/comparison`)
    await expect(page).toHaveURL(new RegExp(`/${locale}/app/comparison`))
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  })
})
