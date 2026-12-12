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
  // E2E-only deterministic bypass for Playwright server-component rendering.
  // Enabled explicitly by test runner env; never a production auth path.
  if (process.env.E2E_AUTH_BYPASS === '1') {
    return {
      getAccessToken: async () => 'e2e-test-token',
      getTenantId: () => process.env.E2E_TENANT_ID ?? '00000000-0000-0000-0000-000000000001'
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
