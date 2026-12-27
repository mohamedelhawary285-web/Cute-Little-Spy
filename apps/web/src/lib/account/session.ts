import 'server-only'

import { createServerClient, type CookieOptions } from '@supabase/ssr'
import { cookies } from 'next/headers'

/**
 * Session and protected cookies for the account flow (spec 002 T009, R4, R12).
 *
 * `lib/auth/server.ts` only READS cookies, because Server Components cannot
 * write them. Sign-in, sign-out, password reset and the invitation acceptance
 * run in Server Actions or Route Handlers, where `cookies().set` is allowed;
 * they use the client below and the named cookie helpers here.
 *
 * R4: the invitation secret travels in a URL fragment, is stored in `invite`
 * (httpOnly, Secure, SameSite=Lax, 24 hours) and is removed from the address
 * bar. R12: `active-tenant` is httpOnly, Secure, SameSite=Lax, one year.
 */
export const ACTIVE_TENANT_COOKIE = 'active-tenant'
export const INVITE_COOKIE = 'invite'

const ONE_HOUR = 60 * 60
export const ACTIVE_TENANT_MAX_AGE = 365 * 24 * ONE_HOUR
export const INVITE_MAX_AGE = 24 * ONE_HOUR

const protectedCookie: CookieOptions = {
  httpOnly: true,
  secure: true,
  sameSite: 'lax',
  path: '/'
}

export const activeTenantOptions: CookieOptions = {
  ...protectedCookie,
  maxAge: ACTIVE_TENANT_MAX_AGE
}

export const inviteCookieOptions: CookieOptions = {
  ...protectedCookie,
  maxAge: INVITE_MAX_AGE
}

/** A Supabase server client that can WRITE auth cookies (Server Actions only). */
export async function createWritableSessionClient() {
  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL
  const supabasePublishableKey = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
  if (!supabaseUrl || !supabasePublishableKey) return null

  const store = await cookies()
  return createServerClient(supabaseUrl, supabasePublishableKey, {
    cookies: {
      getAll() {
        return store.getAll()
      },
      setAll(cookiesToSet) {
        try {
          for (const { name, value, options } of cookiesToSet) {
            store.set(name, value, options)
          }
        } catch {
          // Server Component rendering cannot set cookies. Session refresh is
          // the job of proxy.ts; an action that calls this is in a writable
          // request context and will not hit this branch.
        }
      }
    }
  })
}

export async function readActiveTenant(): Promise<string | null> {
  return (await cookies()).get(ACTIVE_TENANT_COOKIE)?.value ?? null
}

export async function writeActiveTenant(tenantId: string): Promise<void> {
  ;(await cookies()).set(ACTIVE_TENANT_COOKIE, tenantId, activeTenantOptions)
}

export async function clearActiveTenant(): Promise<void> {
  ;(await cookies()).set(ACTIVE_TENANT_COOKIE, '', {
    ...activeTenantOptions,
    maxAge: 0
  })
}

export async function readInviteToken(): Promise<string | null> {
  return (await cookies()).get(INVITE_COOKIE)?.value ?? null
}

export async function writeInviteToken(token: string): Promise<void> {
  ;(await cookies()).set(INVITE_COOKIE, token, inviteCookieOptions)
}

export async function clearInviteToken(): Promise<void> {
  ;(await cookies()).set(INVITE_COOKIE, '', { ...inviteCookieOptions, maxAge: 0 })
}
