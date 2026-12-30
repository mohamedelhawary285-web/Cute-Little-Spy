import { expect, type Page } from '@playwright/test'
import { createServerClient } from '@supabase/ssr'

/**
 * Shared by the production-build specs (`signin.spec.ts`, `lcp.spec.ts`): the
 * session a real sign-in produces, as the cookies the web app reads.
 */

export type Session = { access_token: string; refresh_token: string }
export type Membership = { tenant_id: string; tenant_status: string }

export function jwtHeader(token: string): { alg?: string; kid?: string } {
  const part = token.split('.')[0] ?? ''
  return JSON.parse(Buffer.from(part, 'base64url').toString('utf8'))
}

/** The cookies `setSession` writes, in `@supabase/ssr`'s own encoding. */
export async function sessionCookies(
  supabaseUrl: string,
  publishableKey: string,
  session: Session
) {
  const jar = new Map<string, { name: string; value: string }>()
  const supabase = createServerClient(supabaseUrl, publishableKey, {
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

/** A cold snapshot answers `computing` first; reload until the chart is drawn. */
export async function expectDashboard(page: Page) {
  // The first chart of the dashboard of spec 016.
  const chart = page.getByRole('application', { name: 'Price position' })
  for (let attempt = 0; attempt < 10; attempt++) {
    if (await chart.isVisible()) break
    await page.waitForTimeout(1_000)
    await page.reload()
  }
  await expect(chart).toBeVisible()
}
