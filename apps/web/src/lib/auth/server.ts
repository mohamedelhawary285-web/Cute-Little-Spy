import 'server-only'

import { createServerClient } from '@supabase/ssr'
import { cookies } from 'next/headers'

/**
 * The server-side API context: the caller's verified identity and the active
 * tenant, as far as this application can state them.
 *
 * Identity is established with `getClaims()` — the VERIFIED path — never
 * `getSession()`, which reads the cookie and trusts it (the frontend rules:
 * `getClaims()`/`getUser()` for identity, `proxy.ts` is not a boundary).
 * `getSession()` appears below for exactly one purpose that is NOT identity:
 * obtaining the access-token string to forward in the Authorization header.
 * The API verifies that token against the project JWKS on every request and
 * is the only place an authorization decision is made, so forwarding an
 * unverified string cannot grant anything — it is transport, and the gate
 * above it is the verified `getClaims()` call.
 *
 * The active tenant is read from the `active-tenant` cookie. Setting that
 * cookie is the app shell's job (the tenant switcher arrives with it); a
 * request without it sends no header, and the API answers 400 rather than
 * guessing — the honest shape per the client wrapper's own contract.
 *
 * Without the Supabase env configured there is no session to read at all, and
 * the screen renders its signed-out state: no session is invented.
 */

export type ServerApiContext = {
  getAccessToken: () => Promise<string | null>
  getTenantId: () => string | null
}

export async function getServerApiContext(): Promise<ServerApiContext | null> {
  // E2E-only deterministic bypass, so Playwright can render the signed-in
  // server components without a live Supabase session.
  //
  // Guarded by NODE_ENV as well as the env var, and that second guard is the
  // one that matters. This function is the verified-identity source for every
  // server component, and `multi-tenancy.md` SS4 makes those components the
  // authorization boundary -- `proxy.ts` is never one. An env-var-only guard
  // means a single stray `E2E_AUTH_BYPASS=1` in a deployed environment hands
  // every server component an authenticated context with a hard-coded tenant
  // id and no credentials: full cross-tenant read access, through the boundary,
  // with no sign-in. A production build now cannot take this path at all,
  // whatever the environment says, so the blast radius of that mistake is a
  // failed test run rather than a tenant-isolation breach.
  //
  // This is why the E2E suite runs the DEVELOPMENT server. `next start`
  // forces NODE_ENV=production and ignores an override -- measured, not
  // assumed: under `pnpm start` with `NODE_ENV=test` the dashboard still
  // rendered its signed-out state and no mock figure. So passing `NODE_ENV`
  // beside `E2E_AUTH_BYPASS` does NOT work, and `playwright.config.ts` starts
  // `next dev` instead. If the bypass stops working, check that first: it is
  // the guard doing its job, not a broken test.
  if (process.env.E2E_AUTH_BYPASS === '1' && process.env.NODE_ENV !== 'production') {
    // The tenant comes from the same cookie as below, so a test can choose its
    // own; the mock API keeps one copy of its records per tenant.
    const chosen = (await cookies()).get('active-tenant')?.value
    return {
      // The token is OVERRIDABLE, because the literal below only satisfies
      // the mock API. The real API verifies the signature (RS256 or ES256) against the project JWKS
      // (`current_user._verify`), so a hard-coded string can never
      // authenticate against it; the live harness sets `E2E_ACCESS_TOKEN` to
      // a short-lived token it minted for a seeded user. It is read behind
      // the same bypass guard, so this adds no path a deployment can reach.
      getAccessToken: async () => process.env.E2E_ACCESS_TOKEN ?? 'e2e-test-token',
      getTenantId: () =>
        chosen ?? process.env.E2E_TENANT_ID ?? '00000000-0000-0000-0000-000000000001'
    }
  }

  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL
  const supabasePublishableKey = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY

  if (!supabaseUrl || !supabasePublishableKey) {
    return null
  }

  const cookieStore = await cookies()

  const supabase = createServerClient(supabaseUrl, supabasePublishableKey, {
    cookies: {
      getAll() {
        return cookieStore.getAll()
      },
      // A Server Component may not write cookies; the refresh belongs to
      // proxy.ts, which owns the request's response.
      setAll() {}
    }
  })

  const { data: claimsData } = await supabase.auth.getClaims()
  if (!claimsData?.claims) {
    return null
  }

  const { data: sessionData } = await supabase.auth.getSession()
  const accessToken = sessionData?.session?.access_token ?? null
  if (!accessToken) {
    return null
  }

  const tenantCookie = cookieStore.get('active-tenant')?.value ?? null

  return {
    getAccessToken: async () => accessToken,
    getTenantId: () => tenantCookie
  }
}
