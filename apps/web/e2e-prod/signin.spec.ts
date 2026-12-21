import { expect, test, type Page } from '@playwright/test'
import { createServerClient } from '@supabase/ssr'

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

type Session = { access_token: string; refresh_token: string }
type Membership = { tenant_id: string; tenant_status: string }

function jwtHeader(token: string): { alg?: string; kid?: string } {
  const part = token.split('.')[0] ?? ''
  return JSON.parse(Buffer.from(part, 'base64url').toString('utf8'))
}

/** The cookies `setSession` writes, in `@supabase/ssr`'s own encoding. */
async function sessionCookies(session: Session) {
  const jar = new Map<string, { name: string; value: string }>()
  const supabase = createServerClient(SUPABASE_URL, PUBLISHABLE_KEY, {
    cookies: {
      getAll: () => [...jar.values()],
      setAll: (cookies) => {
        for (const { name, value } of cookies) {
          if (value) jar.set(name, { name, value })
          else jar.delete(name)
        }
      }
    }
  })
  const { error } = await supabase.auth.setSession(session)
  if (error) throw error
  return [...jar.values()]
}

/** A cold snapshot answers `computing` first; reload until the tiles render. */
async function expectDashboardTiles(page: Page) {
  const tile = page.getByText('Competitors tracked', { exact: true })
  for (let attempt = 0; attempt < 10; attempt++) {
    if (await tile.isVisible()) break
    await page.waitForTimeout(1_000)
    await page.reload()
  }
  await expect(tile).toBeVisible()
}

test('without a session the production build renders signed out (no bypass)', async ({ page }) => {
  await page.goto(DASHBOARD)
  await expect(page.getByText('Sign in to see your dashboard.')).toBeVisible()
  await expect(page.getByText('Competitors tracked', { exact: true })).toHaveCount(0)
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
    ...(await sessionCookies(session)).map((cookie) => ({ ...cookie, url: baseURL! })),
    { name: 'active-tenant', value: tenant!.tenant_id, url: baseURL! }
  ])

  // The server component verifies the session and forwards the token; the API
  // answers the dashboard only for a caller it verified itself.
  await page.goto(DASHBOARD)
  await expect(page.getByText('Sign in to see your dashboard.')).toHaveCount(0)
  await expectDashboardTiles(page)
  // Not `getByRole('alert')`: Next's route announcer carries that role too.
  await expect(page.getByText('The dashboard could not be loaded.')).toHaveCount(0)

  // Recorded, not asserted: T090's sign-in-to-dashboard figure (< 3 s).
  const elapsed = Date.now() - started
  test.info().annotations.push({ type: 'sign-in-to-dashboard-ms', description: String(elapsed) })
  console.log(`[prod] sign-in to dashboard: ${elapsed} ms (${alg}, kid ${kid})`)
})
