import { expect, test, type Page } from '@playwright/test'

/**
 * LIVE dashboard coverage (spec 010 US9/US10/US14).
 *
 * Skipped unless `E2E_LIVE_API=1`. Unlike `analysis.spec.ts`, nothing here is
 * faked: the Next server component calls a real FastAPI process, which runs
 * against the local Supabase database with RLS and a real RS256-verified
 * caller. The fixtures are the ones `supabase/seed.sql` creates in `acme`.
 *
 * Run it with `pnpm e2e:live` from the repository root, never by setting the
 * variables by hand: `scripts/live_e2e.mjs` starts the API, mints the token,
 * resolves the ids below (a `db reset` regenerates them) and warms the snapshot
 * cache before Playwright starts.
 *
 * Required environment (all supplied by the live harness):
 *   E2E_LIVE_API=1
 *   E2E_ACCESS_TOKEN      short-lived RS256 token for a seeded analyst
 *   E2E_TENANT_ID         the acme tenant id
 *   E2E_COMPETITOR_A_ID   'Competitor A' company id
 *   E2E_COMPETITOR_B_ID   'Competitor B' company id
 *   E2E_PERIOD_START      optional; defaults to the seed's period below
 */

const live = process.env.E2E_LIVE_API === '1'
const tenantId = process.env.E2E_TENANT_ID ?? ''
const competitorA = process.env.E2E_COMPETITOR_A_ID ?? ''
const competitorB = process.env.E2E_COMPETITOR_B_ID ?? ''

// The period the seed's approved rows land in (2026-12). EVERY navigation pins
// it, because both screens default to the CURRENT month: a bare `/app` asserts
// against next January's empty period the moment the calendar turns, so the
// suite would start failing with no code change at all. The API accepts any
// period start (`_assert_period_valid` checks the shape, not the age), and the
// seed's rows are fixed, so this value is stable.
const PERIOD = process.env.E2E_PERIOD_START ?? '2026-12-01'

const tileLabels = {
  en: [
    'Competitors tracked',
    'Approved records added in the period',
    'Our price index vs market',
    'Features where we lead',
    'Features where we lag',
    'Largest share',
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
    'أكبر حصة',
    'مواقعنا مقابل المنافسين',
    'قائمة المراجعة',
    'حداثة البيانات'
  ]
} as const

// Empty-state copy: a tile showing one of these has NO data, which is the
// failure this suite exists to catch. It must never appear when the live API
// has the seeded figures.
const emptyCopy = [
  'No competitors tracked yet',
  'No approved records in this period',
  'No approved price in this period',
  'No approved feature data in this period',
  'No approved market share in this period',
  'No approved locations in this region',
  'No computed figures yet'
]

function dashboardQuery(competitorIds: string[], granularity = 'month', periodStart = PERIOD) {
  const params = new URLSearchParams()
  for (const id of competitorIds) params.append('competitor_ids', id)
  params.set('granularity', granularity)
  params.set('period_start', periodStart)
  return params.toString()
}

const tilesOf = (page: Page) =>
  page.locator('main section[aria-label] a, main section[aria-label] article')

/**
 * Assert the figures are on screen, or fail with the reason.
 *
 * A cold snapshot cache is the NORMAL state right after `db verify`: the first
 * request for a filter set computes inline, and when that overruns the API's
 * bound the dashboard answers `computing` -- eight `aria-hidden` skeletons and
 * no tiles (contract §3, FR-030) -- while the comparison route skeletons its
 * panels. Asserting straight against that renders the least useful message
 * possible ("expected 9 tiles, got 0") for a screen that is working correctly.
 * The harness warms the cache before Playwright starts; the retries below are
 * the belt to its braces and cover the concurrent case, where both locale
 * projects request the same digest at the same moment.
 */
async function expectFigures(page: Page) {
  const alert = page.getByRole('main').getByRole('alert')
  if (await alert.count()) {
    // An API refusal does not fix itself on a reload: surface what it said.
    throw new Error(`the live API answered with an error: ${(await alert.innerText()).trim()}`)
  }
  await expect(tilesOf(page)).toHaveCount(9)
}

/** Navigate, re-navigating while the screen is still computing. */
async function openFigures(page: Page, url: string) {
  await expect(async () => {
    await page.goto(url)
    await expectFigures(page)
  }).toPass({ timeout: 90_000, intervals: [500, 1_000, 2_000, 5_000] })
}

/**
 * Re-settle the CURRENT url after a client-side re-render. Without this, a
 * re-render that lands on `computing` removes the tile, and `not.toHaveText`
 * passes vacuously against a tile that is not there at all.
 */
async function settleFigures(page: Page) {
  await expect(async () => {
    if ((await tilesOf(page).count()) !== 9) await page.reload()
    await expectFigures(page)
  }).toPass({ timeout: 90_000, intervals: [500, 1_000, 2_000, 5_000] })
}

test.describe('spec 010 live dashboard (real API, real database)', () => {
  test.skip(
    !live,
    'live suite: run `pnpm e2e:live` -- it starts the API, mints the token and warms the cache'
  )

  test.beforeAll(() => {
    // Fail loudly rather than skip silently: a live run without these is a
    // misconfigured harness, and a green suite that proved nothing is worse
    // than a red one.
    for (const [name, value] of Object.entries({
      E2E_TENANT_ID: tenantId,
      E2E_COMPETITOR_A_ID: competitorA,
      E2E_COMPETITOR_B_ID: competitorB
    })) {
      if (!value) throw new Error(`${name} must be set for the live suite`)
    }
  })

  test('renders all 9 KPI tiles with live values', async ({ page }, testInfo) => {
    const locale = testInfo.project.name as 'en' | 'ar'
    // Pinned filter set, not a bare `/app`: the default period is the current
    // month, and the seed's approved rows are not in it.
    await openFigures(page, `/${locale}/app?${dashboardQuery([competitorA, competitorB])}`)

    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    // Scoped to `main`: the Next dev-tools badge is itself role="alert", and a
    // whole-page locator would fail on the harness rather than on the product.
    await expect(page.getByRole('main').getByRole('alert')).toHaveCount(0)
    await expect(page.getByText(/sign in|سجّل الدخول/i)).toHaveCount(0)

    for (const label of tileLabels[locale]) {
      await expect(page.getByText(label, { exact: true })).toBeVisible()
    }

    await expect(tilesOf(page)).toHaveCount(9)

    // Every tile carries a real figure, not an empty state. The numeric tiles
    // must show a numeral; `\p{Nd}` is used because ar-SA renders Arabic-Indic
    // digits, which `\d` does not match.
    for (const label of tileLabels[locale].slice(0, 7)) {
      const tile = page.getByRole('link', { name: new RegExp(`^${label}`) })
      await expect(tile).toBeVisible()
      await expect(tile).toContainText(/\p{Nd}/u)
    }

    for (const text of emptyCopy) {
      await expect(page.getByText(text)).toHaveCount(0)
    }

    // Review queue is an affordance, and its target is a real route.
    const reviewQueue = page.getByRole('link', { name: new RegExp(tileLabels[locale][7]) })
    await expect(reviewQueue).toBeVisible()
    await expect(reviewQueue).toHaveAttribute('href', /\/app\//)
  })

  test('populates the competitor control from the live comparison and re-fetches on change', async ({
    page
  }, testInfo) => {
    const locale = testInfo.project.name as 'en' | 'ar'
    const query = dashboardQuery([competitorA, competitorB])
    await openFigures(page, `/${locale}/app?${query}`)

    // "Select all", then the companies the live API returned, by name.
    const options = page.locator('form fieldset').first().getByRole('checkbox')
    await expect(options).toHaveCount(3)
    await expect(page.getByRole('checkbox', { name: 'Competitor A' })).toBeChecked()
    await expect(page.getByRole('checkbox', { name: 'Competitor B' })).toBeChecked()
    // Own company is not selectable as a competitor.
    await expect(page.getByRole('checkbox', { name: 'Acme Retail Co' })).toHaveCount(0)

    const competitorsTile = page.getByRole('link', {
      name: new RegExp(`^${tileLabels[locale][0]}`)
    })
    await expect(competitorsTile).toHaveCount(1)
    const before = (await competitorsTile.innerText()).trim()

    // Removing one competitor must change the figure, and the figure can only
    // come from the API: a cached page could not produce a different value.
    await page.getByRole('checkbox', { name: 'Competitor B' }).uncheck()
    const rerender = page.waitForResponse(
      (response) =>
        response.url().includes(`/${locale}/app`) && response.request().resourceType() === 'fetch'
    )
    await page.getByRole('button', { name: /Apply|تطبيق/i }).click()
    await rerender
    // The new filter set is a new digest, so the re-render can land on
    // `computing` before the comparison below: settle it, or the assertion
    // would pass against a tile that is absent rather than changed.
    await settleFigures(page)

    await expect(page).toHaveURL(new RegExp(`competitor_ids=${competitorA}`))
    await expect(page).not.toHaveURL(new RegExp(`competitor_ids=${competitorB}`))
    await expect(page).toHaveURL(new RegExp(`granularity=month`))
    await expect(page).toHaveURL(new RegExp(`period_start=${PERIOD}`))

    // The rendered value follows the filter set, which is the end-to-end proof
    // that the server called the API again rather than replaying a cache.
    await expect(competitorsTile).not.toHaveText(before)
  })

  test('comparison route renders live figures for the same filter set', async ({
    page
  }, testInfo) => {
    const locale = testInfo.project.name as 'en' | 'ar'
    const query = dashboardQuery([competitorA, competitorB])
    // The comparison route skeletons its panels while computing, so gate on the
    // live company names rather than on the headings, which render regardless.
    await expect(async () => {
      await page.goto(`/${locale}/app/comparison?${query}`)
      await expect(page.getByRole('main').getByRole('alert')).toHaveCount(0)
      await expect(page.getByRole('main').getByText('Competitor B').first()).toBeVisible()
    }).toPass({ timeout: 90_000, intervals: [500, 1_000, 2_000, 5_000] })

    await expect(
      page.getByRole('heading', { name: /Feature matrix|مصفوفة الميزات/i })
    ).toBeVisible()
    await expect(page.getByRole('heading', { name: /Prices|الأسعار/i })).toBeVisible()

    // Both selected competitors and our own company appear in the figures.
    await expect(page.getByRole('main').getByText('Acme Retail Co').first()).toBeVisible()
    await expect(page.getByRole('main').getByText('Competitor A').first()).toBeVisible()
    await expect(page.getByRole('main').getByText('Competitor B').first()).toBeVisible()
  })

  test('comparison without a competitor asks for one', async ({ page }, testInfo) => {
    const locale = testInfo.project.name as 'en' | 'ar'
    // No competitor_ids: `/analysis/comparison` refuses with
    // `comparison_no_competitors` (contract §6). The screen must ask for one
    // (US9 sc.7), neither failing nor showing an empty matrix. The period is
    // pinned even here: an unpinned URL defaults to the current month, so the
    // request this test makes would silently change with the calendar.
    await page.goto(`/${locale}/app/comparison?${dashboardQuery([])}`)

    await expect(
      page.getByText(/Select at least one competitor|اختر منافسًا واحدًا على الأقل/)
    ).toBeVisible()
    await expect(page.getByRole('main').getByRole('alert')).toHaveCount(0)
  })
})
