import { expect, test, type Page } from '@playwright/test'

/**
 * Spec 010 frontend coverage (US9/US10/US14, T078).
 *
 * Runs against a deterministic local mock API (see e2e/mock-api.mjs) and an
 * explicit E2E-only server auth bypass (E2E_AUTH_BYPASS=1 set by Playwright
 * webServer env). This exercises the real signed-in server-rendered screens and
 * KPI tile rendering without touching backend/DB.
 *
 * Both locales are real projects in playwright.config.ts, so every test below
 * runs once in `en` (LTR) and once in `ar` (RTL); a test never hard-codes a
 * language. Response MODES (viewer, forbidden, stale, ...) are carried by
 * `project_id` because it is the one filter the screens forward verbatim --
 * the mapping is documented in mock-api.mjs.
 */

const mode = (n: number) => `00000000-0000-4000-8000-0000000000${String(n).padStart(2, '0')}`

const T = {
  en: {
    apply: 'Apply',
    filters: 'Filters',
    allRegions: 'All regions',
    selectAtLeastOne: 'Select at least one competitor to compare.',
    staleNotice: 'Recomputing - the figures are the last computed values.',
    freshnessRecomputing: 'Recomputing now',
    emptyPrice: 'No approved price in this period - approve a price list to see your index.',
    computing: 'Working this out for the first time.',
    selectAll: 'Select all competitors',
    holds: 'Holds',
    doesNotHold: 'Does not hold',
    notKnown: 'Not known',
    loadFailed: 'The dashboard could not be loaded.'
  },
  ar: {
    apply: 'تطبيق',
    filters: 'عوامل التصفية',
    allRegions: 'كل المناطق',
    selectAtLeastOne: 'اختر منافسًا واحدًا على الأقل للمقارنة.',
    staleNotice: 'جارٍ إعادة الحساب - الأرقام المعروضة هي آخر القيم المحسوبة.',
    freshnessRecomputing: 'جارٍ إعادة الحساب الآن',
    emptyPrice: 'لا يوجد سعر معتمد في هذه الفترة - اعتمد قائمة أسعار لعرض المؤشر.',
    computing: 'نجري هذا الحساب للمرة الأولى.',
    selectAll: 'تحديد كل المنافسين',
    holds: 'متوفرة',
    doesNotHold: 'غير متوفرة',
    notKnown: 'غير معروفة',
    loadFailed: 'تعذّر تحميل اللوحة.'
  }
} as const

type Locale = keyof typeof T

function locale(testInfo: { project: { name: string } }): Locale {
  return testInfo.project.name as Locale
}

const money = (l: Locale, n: number) =>
  new Intl.NumberFormat(l, { style: 'currency', currency: 'SAR', maximumFractionDigits: 2 }).format(
    n
  )
const number = (l: Locale, n: number) =>
  new Intl.NumberFormat(l, { maximumFractionDigits: 1 }).format(n)

async function signedIn(page: Page, locale: Locale, path: string) {
  await page.goto(`/${locale}${path}`)
  await expect(page.locator('html')).toHaveAttribute('lang', locale)
  await expect(page.locator('html')).toHaveAttribute('dir', locale === 'ar' ? 'rtl' : 'ltr')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByText(/sign in|سجّل الدخول/i)).toHaveCount(0)
}

const tiles = (page: Page) =>
  page.locator('main section[aria-label] a, main section[aria-label] article')

test.describe('US9 - the comparison', () => {
  test('sc.1: three chosen competitors make four columns and the fourth never appears', async ({
    page
  }, testInfo) => {
    const l = locale(testInfo)
    await signedIn(page, l, '/app/comparison')

    for (const name of ['Beta', 'Gamma', 'Delta']) {
      await page.getByRole('checkbox', { name, exact: true }).check()
    }
    await page.getByRole('button', { name: T[l].apply }).click()
    await expect(page).toHaveURL(/competitor_ids=/)

    const headers = page.locator('table').first().getByRole('columnheader')
    await expect(headers).toHaveCount(5) // feature + our company + the three chosen
    // Inside the page: the navigation lists every company we follow.
    await expect(page.locator('main').getByText('Epsilon')).toHaveCount(0)
  })

  test('sc.2: not known is visibly distinct from does not hold', async ({ page }, testInfo) => {
    const l = locale(testInfo)
    await signedIn(page, l, '/app/comparison')
    const matrix = page.locator('section[aria-labelledby="matrix-heading"]')

    await expect(matrix.getByText(T[l].holds, { exact: true }).first()).toBeVisible()
    await expect(matrix.getByText(T[l].doesNotHold, { exact: true }).first()).toBeVisible()
    await expect(matrix.getByText(T[l].notKnown, { exact: true }).first()).toBeVisible()

    // Three states, three different glyphs -- colour is never the only carrier.
    for (const glyph of ['✓', '✕', '?']) {
      await expect(matrix.getByText(glyph, { exact: true }).first()).toBeVisible()
    }
  })

  test('sc.3: every amount is locale-formatted in the tenant currency', async ({
    page
  }, testInfo) => {
    const l = locale(testInfo)
    await signedIn(page, l, '/app/comparison')
    const prices = page.locator('section[aria-labelledby="prices-heading"]')
    await expect(prices.getByText(money(l, 12), { exact: true }).first()).toBeVisible()
    await expect(prices.getByText(money(l, 15), { exact: true }).first()).toBeVisible()
  })

  test('sc.4: an above-average competitor indexes above 100, on our scale too', async ({
    page
  }, testInfo) => {
    const l = locale(testInfo)
    await signedIn(page, l, '/app/comparison')
    const prices = page.locator('section[aria-labelledby="prices-heading"]')
    await expect(prices.getByText(number(l, 120), { exact: true })).toBeVisible()
    await expect(prices.getByText(number(l, 96), { exact: true })).toBeVisible()
  })

  test('sc.5: presence counts per company in the filtered region', async ({ page }, testInfo) => {
    const l = locale(testInfo)
    await signedIn(page, l, '/app/comparison')
    const presence = page.locator('section[aria-labelledby="presence-heading"]')
    await expect(presence.getByText(number(l, 23), { exact: true })).toBeVisible()
    await expect(presence.getByText(number(l, 8), { exact: true })).toBeVisible()
  })

  test('sc.6: the screen states the filter set and the records behind the figures', async ({
    page
  }, testInfo) => {
    const l = locale(testInfo)
    // Explicit period: the page otherwise defaults to the CURRENT month, and
    // the assertion below would start failing on the first of the next one.
    await signedIn(page, l, '/app/comparison?granularity=month&period_start=2026-12-01')
    const active = page.locator('section[aria-label="' + T[l].filters + '"]')
    await expect(active).toContainText(T[l].allRegions)
    await expect(active).toContainText('2026-12')

    // ui-contract §6: each figure shows the approved records behind it.
    const prices = page.locator('section[aria-labelledby="prices-heading"]')
    await expect(prices.getByText(l === 'en' ? /approved records?/ : /سجل/).first()).toBeVisible()
  })

  test('sc.7: no competitor selected is a named empty state, not an error', async ({
    page
  }, testInfo) => {
    const l = locale(testInfo)
    await signedIn(page, l, `/app/comparison?project_id=${mode(7)}`)
    await expect(page.getByText(T[l].selectAtLeastOne)).toBeVisible()
    // Scoped to main: Next's route announcer is itself role=alert.
    await expect(page.locator('main [role="alert"]')).toHaveCount(0)
  })
})

test.describe('US10 - the executive dashboard', () => {
  test('sc.1: nine items for a reviewer, eight for a Viewer, no gap', async ({
    page
  }, testInfo) => {
    const l = locale(testInfo)
    await signedIn(page, l, '/app')
    await expect(tiles(page)).toHaveCount(9)
    await expect(page.getByRole('link', { name: /Review queue|قائمة المراجعة/i })).toBeVisible()

    await signedIn(page, l, `/app?project_id=${mode(1)}`)
    await expect(tiles(page)).toHaveCount(8)
    await expect(page.getByRole('link', { name: /Review queue|قائمة المراجعة/i })).toHaveCount(0)
  })

  test('sc.2: activating a KPI opens its source view with the filter set applied', async ({
    page
  }, testInfo) => {
    const l = locale(testInfo)
    await signedIn(page, l, '/app')
    await tiles(page).first().click()
    await expect(page).toHaveURL(/\/app\/comparison/)
    await expect(page).toHaveURL(/granularity=month/)
    await expect(page).toHaveURL(/period_start=/)
  })

  test('sc.3: no approved price is a named empty state, never a bare zero', async ({
    page
  }, testInfo) => {
    const l = locale(testInfo)
    await signedIn(page, l, `/app?project_id=${mode(6)}`)
    const tile = page.locator('a', { hasText: T[l].emptyPrice })
    await expect(tile).toBeVisible()
    await expect(tile).not.toHaveText(/^0$|^—$/)
  })

  test('sc.4: a refused session sees the standard problem and no aggregate', async ({
    page
  }, testInfo) => {
    const l = locale(testInfo)
    await page.goto(`/${l}/app?project_id=${mode(2)}`)
    const alert = page.locator('main [role="alert"]')
    await expect(alert).toBeVisible()
    await expect(alert).toContainText(T[l].loadFailed)
    await expect(tiles(page)).toHaveCount(0)
  })

  test('sc.5: a stale figure keeps its numbers and shows the recomputing marker', async ({
    page
  }, testInfo) => {
    const l = locale(testInfo)
    await signedIn(page, l, `/app?project_id=${mode(3)}`)
    await expect(page.getByText(T[l].staleNotice)).toBeVisible()
    await expect(page.getByText(T[l].freshnessRecomputing)).toBeVisible()
    await expect(tiles(page)).toHaveCount(9)
  })

  test('a dead-lettered recompute shows the failure, not a spinner', async ({ page }, testInfo) => {
    const l = locale(testInfo)
    await signedIn(page, l, `/app?project_id=${mode(4)}`)
    await expect(page.getByText(/TimeoutError: aggregate exceeded its budget/)).toBeVisible()
    await expect(page.getByText(T[l].freshnessRecomputing)).toHaveCount(0)
    await expect(tiles(page)).toHaveCount(9)
  })

  test('a first-ever question shows computing skeletons, not empty tiles', async ({
    page
  }, testInfo) => {
    const l = locale(testInfo)
    await page.goto(`/${l}/app?project_id=${mode(5)}`)
    await expect(page.getByText(T[l].computing)).toBeVisible()
    await expect(tiles(page)).toHaveCount(0)
  })
})

test('SC-009: a comparison of at least three competitors in three interactions', async ({
  page
}, testInfo) => {
  const l = locale(testInfo)
  await signedIn(page, l, '/app')
  // An interaction is one control activation the analyst performs: a
  // navigation, a selection commit, or a submit. Everything else here is
  // assertion, not gesture.
  let interactions = 0

  await tiles(page).first().click() // 1: leave the landing view for the comparison
  interactions += 1
  await expect(page).toHaveURL(/\/app\/comparison/)

  await page.getByRole('checkbox', { name: T[l].selectAll }).check() // 2: commit the set
  interactions += 1

  await page.getByRole('button', { name: T[l].apply }).click() // 3: apply it
  interactions += 1

  // The pre-Apply comparison already renders every fixture company, so an
  // immediate count could pass without the submission. Wait for the URL the
  // submit produces, then retry the count itself: minus the feature column and
  // our own company, at least three competitor columns must survive.
  await expect(page).toHaveURL(/competitor_ids=/)
  const headers = page.locator('table').first().getByRole('columnheader')
  await expect.poll(async () => (await headers.count()) - 2).toBeGreaterThanOrEqual(3)
  expect(interactions).toBeLessThanOrEqual(3)
})
