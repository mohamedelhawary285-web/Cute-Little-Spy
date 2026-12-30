import { expect, test } from '@playwright/test'

import en from '../messages/en.json' with { type: 'json' }
import { expectDashboard, sessionCookies, type Membership, type Session } from './session'

/**
 * Spec 015 SC-001: each page is readable in under 2 seconds, on the production
 * build with a real sign-in. "Readable" is when the browser has the whole
 * document and shows its heading; the pages are rendered on the server.
 *
 * `pnpm e2e:prod` runs it with the small seed. The stated volume needs the
 * large customer: `pnpm run db:seed:scale`, then
 * E2E_PROD_EMAIL=staging-owner@staging.example pnpm e2e:prod e2e-prod/pages.spec.ts
 * On its own, because the API answers 600 requests a minute.
 */

const API = process.env.E2E_PROD_API_BASE_URL ?? ''
const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL ?? ''
const PUBLISHABLE_KEY = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? ''
const EMAIL = process.env.E2E_PROD_EMAIL ?? 'analyst@acme.example'
const PASSWORD = process.env.E2E_PROD_PASSWORD ?? 'local-dev-password'
const PERIOD = process.env.E2E_PERIOD_START ?? '2026-12-01'
const BUDGET_MS = 2000

test.skip(!API || !SUPABASE_URL || !PUBLISHABLE_KEY, 'run through `pnpm e2e:prod`')

test('every page is readable within its budget', async ({ page, context, request, baseURL }) => {
  test.setTimeout(180_000)
  const signIn = await request.post(`${API}/auth/sign-in`, {
    data: { email: EMAIL, password: PASSWORD }
  })
  expect(signIn.status()).toBe(200)
  const session = (await signIn.json()) as Session
  const me = await request.get(`${API}/me`, {
    headers: { authorization: `Bearer ${session.access_token}` }
  })
  const { memberships } = (await me.json()) as { memberships: Membership[] }
  const tenant = memberships.find((m) => m.tenant_status === 'active')!
  await context.addCookies([
    ...(await sessionCookies(SUPABASE_URL, PUBLISHABLE_KEY, session)).map((cookie) => ({
      ...cookie,
      url: baseURL!
    })),
    { name: 'active-tenant', value: tenant.tenant_id, url: baseURL! }
  ])

  const dashboard = `/en/app?period_start=${PERIOD}`
  await page.goto(dashboard)
  await expectDashboard(page)
  const first = async (selector: string) =>
    (await page.locator(selector).first().getAttribute('href'))!
  const products = (await page
    .getByRole('navigation', { name: 'Main' })
    .getByRole('link', { name: 'Competitor A', exact: true })
    .getAttribute('href'))!
  await page.goto(products)
  const product = await first('main table tbody th a')
  const company = products.replace(/\/products$/, '')

  const slow: string[] = []
  // Each with something only its records can put there: a refusal has a heading too.
  for (const [name, path, record] of [
    ['dashboard', dashboard, '[role="application"]'],
    ['competitors', '/en/app/competitors', 'tbody th a'],
    ['price changes', `/en/app/competitors/price-changes?month=${PERIOD}`, 'tbody tr'],
    ['products', products, 'tbody th a'],
    ['product', product, 'tbody tr'],
    ['branches', `${company}/branches`, 'a[href*="branch="]'],
    ['campaigns', `${company}/campaigns?period=all`, 'tbody tr']
  ] as const) {
    const times: number[] = []
    for (let run = 0; run < 5; run++) {
      await page.goto(path, { waitUntil: 'domcontentloaded' })
      await expect(page.locator('main h1')).not.toHaveText(en.Records.page.failed)
      await expect(page.locator('main').locator(record).first()).toBeVisible()
      times.push(
        await page.evaluate(() => {
          const [visit] = performance.getEntriesByType('navigation')
          return Math.round((visit as PerformanceNavigationTiming).domContentLoadedEventEnd)
        })
      )
    }
    times.sort((a, b) => a - b)
    console.log(`[pages] ${name}: median ${times[2]} ms, slowest ${times[4]} ms`)
    if (times[2]! >= BUDGET_MS) slow.push(`${name} ${times[2]} ms`)
  }
  expect(slow, `over ${BUDGET_MS} ms`).toEqual([])
})
