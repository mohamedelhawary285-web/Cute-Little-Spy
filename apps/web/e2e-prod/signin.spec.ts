import { expect, test, type Page } from '@playwright/test'

import en from '../messages/en.json' with { type: 'json' }
import { forgetTries, newVisitor } from './people'
import {
  expectDashboard,
  jwtHeader,
  sessionCookies,
  type Membership,
  type Session
} from './session'

/**
 * Real sign-in against the production build (spec 010 T090, A29).
 *
 * Run through `pnpm e2e:prod`, never by hand: the harness starts the API with
 * only `SUPABASE_URL` (it fetches the JWKS itself), builds the app and serves
 * it with `next start`, where the E2E bypass cannot run.
 *
 * Nothing here is minted or injected. The token comes from GoTrue through the
 * API's own `POST /auth/sign-in`; the session is installed with the library's
 * own cookie encoding (`setSession`), as the sign-in page will do once it is
 * built; the server component verifies it with `getClaims()`; and the API
 * verifies the forwarded token against the keys it fetched at startup.
 */

const API = process.env.E2E_PROD_API_BASE_URL ?? ''
const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL ?? ''
const PUBLISHABLE_KEY = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? ''
const EMAIL = process.env.E2E_PROD_EMAIL ?? 'analyst@acme.example'
const PASSWORD = process.env.E2E_PROD_PASSWORD ?? 'local-dev-password'
// The seed's approved rows land in 2026-12; pinning it keeps the dashboard off
// an empty current month (the same reason `live-dashboard.spec.ts` pins it).
const PERIOD = process.env.E2E_PERIOD_START ?? '2026-12-01'
const DASHBOARD = `/en/app?granularity=month&period_start=${PERIOD}`

test.skip(!API || !SUPABASE_URL || !PUBLISHABLE_KEY, 'run through `pnpm e2e:prod`')

test('without a session the production build sends the visitor to sign-in (no bypass)', async ({
  page
}) => {
  // Spec 002 T031: the app layout no longer renders a signed-out message;
  // it sends the visitor to sign-in, carrying the page they opened as `next`.
  await page.goto(DASHBOARD)
  await expect(page).toHaveURL(/\/en\/sign-in\?next=/)
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await expect(page.getByText('Average 100')).toHaveCount(0)
})

test('a forged token is refused by the API', async ({ request }) => {
  const signIn = await request.post(`${API}/auth/sign-in`, {
    data: { email: EMAIL, password: PASSWORD }
  })
  expect(signIn.status()).toBe(200)
  const { access_token } = (await signIn.json()) as Session
  const [header, payload, signature] = access_token.split('.')
  const forged = `${header}.${payload}.${signature?.slice(0, -4)}AAAA`
  const me = await request.get(`${API}/me`, { headers: { authorization: `Bearer ${forged}` } })
  expect(me.status()).toBe(401)
})

test('real Supabase sign-in reaches the authenticated dashboard', async ({
  page,
  context,
  request,
  baseURL
}) => {
  const started = Date.now()

  // The product's sign-in path: the API's throttled proxy to GoTrue.
  const signIn = await request.post(`${API}/auth/sign-in`, {
    data: { email: EMAIL, password: PASSWORD }
  })
  expect(signIn.status()).toBe(200)
  const session = (await signIn.json()) as Session

  // Issued by the project, not by a harness: its kid is in the project's JWKS.
  const { alg, kid } = jwtHeader(session.access_token)
  expect(['ES256', 'RS256']).toContain(alg)
  const jwks = (await (
    await request.get(`${SUPABASE_URL}/auth/v1/.well-known/jwks.json`)
  ).json()) as {
    keys: Array<{ kid?: string }>
  }
  expect(jwks.keys.map((key) => key.kid)).toContain(kid)

  // An authenticated API route, verified by the API's startup JWKS.
  const me = await request.get(`${API}/me`, {
    headers: { authorization: `Bearer ${session.access_token}` }
  })
  expect(me.status()).toBe(200)
  const memberships = ((await me.json()) as { memberships: Membership[] }).memberships
  const tenant = memberships.find((membership) => membership.tenant_status === 'active')
  expect(tenant, 'the seeded user has an active membership').toBeTruthy()

  await context.addCookies([
    ...(await sessionCookies(SUPABASE_URL, PUBLISHABLE_KEY, session)).map((cookie) => ({
      ...cookie,
      url: baseURL!
    })),
    { name: 'active-tenant', value: tenant!.tenant_id, url: baseURL! }
  ])

  // The server component verifies the session and forwards the token; the API
  // answers the dashboard only for a caller it verified itself.
  await page.goto(DASHBOARD)
  await expect(page.getByText('Sign in to open this page.')).toHaveCount(0)
  await expectDashboard(page)
  // Not `getByRole('alert')`: Next's route announcer carries that role too.
  await expect(page.getByText('The page did not load')).toHaveCount(0)

  // Recorded, not asserted: SC-005 is measured below, through the form.
  const elapsed = Date.now() - started
  test.info().annotations.push({ type: 'sign-in-to-dashboard-ms', description: String(elapsed) })
  console.log(`[prod] sign-in to dashboard: ${elapsed} ms (${alg}, kid ${kid})`)
})

// ---------------------------------------------------------------------------
// From the button to the first page (spec 002 T099, SC-005)
// ---------------------------------------------------------------------------

const FIRST_PAGE_BUDGET_MS = 3000
const RUNS = 5
/**
 * A normal connection: "Fast 4G" as Chrome's developer tools have it, 9 Mbit/s
 * down, 1.5 up and 60 ms, with their corrections (0.9 of the speed, 2.75 times
 * the delay for each request). Ordinary mobile use, and slower than office
 * Wi-Fi. Only the browser is slowed: the API and Supabase are on this computer.
 */
const NORMAL_CONNECTION = {
  offline: false,
  latency: 60 * 2.75,
  downloadThroughput: ((9 * 1_000_000) / 8) * 0.9,
  uploadThroughput: ((1.5 * 1_000_000) / 8) * 0.9
}

for (const [who, email, path, content] of [
  // Something only the team's own data can put there: not the frame or the skeleton.
  [
    'an Analyst, on the dashboard',
    'analyst@acme.example',
    '/en/app',
    (page: Page) => page.getByRole('heading', { level: 1, name: /^Our prices / })
  ],
  [
    'a Field Supervisor, on My area',
    'supervisor@acme.example',
    '/en/app/my-area',
    (page: Page) => page.getByRole('main').getByRole('listitem').filter({ hasText: 'Kingdom' })
  ]
] as const) {
  test(`SC-005: from the button to the first page, ${who}`, async ({ browser, baseURL }) => {
    test.setTimeout(120_000)
    const visitors: string[] = []
    const times: number[] = []
    try {
      for (let run = 0; run < RUNS; run++) {
        // Each time a new browser: nothing of the app is kept from the last visit.
        const context = await browser.newContext({ baseURL })
        visitors.push(await newVisitor(context))
        const page = await context.newPage()
        const network = await context.newCDPSession(page)
        await network.send('Network.enable')
        await network.send('Network.emulateNetworkConditions', NORMAL_CONNECTION)
        await page.goto('/en/sign-in')
        await page.waitForFunction(() => document.documentElement.dataset.hydrated === 'true')
        await page.getByLabel(en.Account.email, { exact: true }).fill(email)
        await page.getByLabel(en.Account.password, { exact: true }).fill(PASSWORD)
        const button = page.getByRole('button', { name: en.Account.signIn, exact: true })

        const pressed = Date.now()
        await Promise.all([content(page).waitFor({ timeout: 20_000 }), button.click()])
        times.push(Date.now() - pressed)

        expect(new URL(page.url()).pathname).toBe(path)
        const waited = await page.evaluate(() => {
          const [visit] = performance.getEntriesByType('navigation')
          return (visit as PerformanceNavigationTiming).responseStart
        })
        expect(waited, 'the connection is slowed').toBeGreaterThanOrEqual(NORMAL_CONNECTION.latency)
        await context.close()
      }
    } finally {
      forgetTries([email], visitors)
    }

    const median = [...times].sort((a, b) => a - b)[Math.floor(RUNS / 2)]!
    console.log(`[sign-in] ${who}: median ${median} ms (runs: ${times.join(', ')})`)
    test.info().annotations.push({ type: 'sign-in-median-ms', description: String(median) })
    expect(median).toBeLessThan(FIRST_PAGE_BUDGET_MS)
  })
}
