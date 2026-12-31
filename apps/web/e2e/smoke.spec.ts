import { expect, test } from '@playwright/test'

test('the start page leads into the app, in the active locale and direction', async ({
  page
}, testInfo) => {
  const locale = testInfo.project.name
  const direction = locale === 'ar' ? 'rtl' : 'ltr'

  // FR-012 (spec 002 T028): `/` has no page of its own. The mock suite runs
  // signed in (E2E_AUTH_BYPASS), so the start page goes through `/enter`
  // into the app; signed out it goes to sign-in (e2e-prod/account.spec.ts).
  await page.goto(`/${locale}`)

  await expect(page).toHaveURL(new RegExp(`/${locale}/app$`))
  await expect(page.locator('html')).toHaveAttribute('lang', locale)
  await expect(page.locator('html')).toHaveAttribute('dir', direction)
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
})

// Every test here is signed in without an address to read (E2E_AUTH_BYPASS).
// `/enter` sends a person without a team to this page, so it must not send
// them back: the browser would go round until it gives up.
test('the page for a person without a team stays when their address cannot be read', async ({
  page
}, testInfo) => {
  const locale = testInfo.project.name
  await page.goto(`/${locale}/no-tenant`)

  await expect(page).toHaveURL(new RegExp(`/${locale}/no-tenant$`))
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.locator('main, body').first()).toContainText(
    locale === 'ar' ? 'اطلب من أحد المسؤولين دعوتك' : 'Ask an administrator to invite you'
  )
})
