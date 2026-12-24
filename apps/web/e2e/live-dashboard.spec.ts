import { expect, test, type Page, type TestInfo } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }

/**
 * LIVE dashboard and comparison (spec 015 US14, spec 010 US9). Each run leaves
 * one new competitor per language awaiting review; `pnpm db:verify` clears it.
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

function dashboardQuery(competitorIds: string[], granularity = 'month', periodStart = PERIOD) {
  const params = new URLSearchParams()
  for (const id of competitorIds) params.append('competitor_ids', id)
  params.set('granularity', granularity)
  params.set('period_start', periodStart)
  return params.toString()
}

const words = (info: TestInfo) => (info.project.name === 'ar' ? ar : en)

const PRODUCTS = 'main tbody tr'
const BRANCHES = 'main li:has(> a[href*="branch="])'

/**
 * How many approved records the list on screen holds, over all its pages. An
 * Analyst's list also has the others, which say so beside the name.
 */
async function approved(page: Page, info: TestInfo, rows: string) {
  const t = words(info).Records
  const other = new RegExp(Object.values(t.state).join('|'))
  const next = page.getByRole('main').getByRole('link', { name: t.list.nextPage, exact: true })
  let count = 0
  for (;;) {
    const all = page.locator(rows)
    const name = rows === PRODUCTS ? all.locator('th') : all
    count += (await all.count()) - (await name.filter({ hasText: other }).count())
    if (!(await next.count())) return count
    const before = page.url()
    await next.click()
    await expect(page).not.toHaveURL(before)
  }
}

test.describe('live dashboard and comparison (real API, real database)', () => {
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

  // Spec 015 US14: the dashboard, against the real database.
  test('shows our index, and each figure opens as many records (V31)', async ({ page }, info) => {
    test.setTimeout(120_000)
    const t = words(info)
    const dashboard = `/${info.project.name}/app?period_start=${PERIOD}`
    // A first question is answered with `computing`; ask again until it is there.
    await expect(async () => {
      await page.goto(dashboard)
      await expect(page.locator('[data-standing="down"]')).toHaveCount(1)
    }).toPass({ timeout: 90_000, intervals: [500, 1_000, 2_000, 5_000] })
    await expect(page.locator('[data-standing="down"]')).toContainText('Acme Retail Co')
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(/%|تساوي|match/)
    await expect(page.getByRole('heading', { name: t.Dashboard.needsWork })).toBeVisible()

    const table = page.getByRole('main').getByRole('table')
    await expect(table.locator('tbody tr')).toHaveCount(4)
    const row = table.locator('tbody tr').filter({ hasText: 'Competitor A' })
    for (const [column, address, rows] of [
      [0, /products$/, PRODUCTS],
      [2, /branches$/, BRANCHES]
    ] as const) {
      const figure = row.locator('td').nth(column).getByRole('link')
      const stated = Number(await figure.innerText())
      const href = (await figure.getAttribute('href'))!
      expect(href).toMatch(address)
      await page.goto(href)
      expect(await approved(page, info, rows), href).toBe(stated)
      await page.goto(dashboard)
    }
    // The seed has no price change; test_market_summary.py and the mock suite do.
  })

  test('a competitor is added, and refused with a wrong website', async ({ page }, info) => {
    const t = words(info).Records
    const name = `Live ${info.project.name} ${Date.now()}`
    await page.goto(`/${info.project.name}/app/competitors`)
    await page.waitForFunction(
      () => document.documentElement.getAttribute('data-hydrated') === 'true'
    )
    await page.getByRole('button', { name: t.competitor.add }).click()
    const form = page.getByRole('dialog')
    await form.getByLabel(t.competitor.name).fill(name)
    await form.getByLabel(t.competitor.website).fill('not an address')
    await form.getByRole('button', { name: t.competitor.save }).click()
    await expect(form.getByLabel(t.competitor.website)).toHaveAttribute('aria-invalid', 'true')
    await form.getByLabel(t.competitor.website).fill('example.com')
    await form.getByRole('button', { name: t.competitor.save }).click()
    await expect(form).toHaveCount(0, { timeout: 20_000 })
    const waiting = page.getByRole('listitem').filter({ hasText: name })
    await expect(waiting).toContainText(t.state.awaiting, { timeout: 15_000 })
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
