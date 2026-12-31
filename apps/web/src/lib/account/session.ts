import 'server-only'

import { createServerClient, type CookieOptions } from '@supabase/ssr'
import { cookies } from 'next/headers'

import { sessionCookieOptions } from '@/lib/auth/session-cookie'
import { logFault } from '@/lib/log'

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
const ACTIVE_TENANT_COOKIE = 'active-tenant'
const INVITE_COOKIE = 'invite'

const ONE_HOUR = 60 * 60
const ACTIVE_TENANT_MAX_AGE = 365 * 24 * ONE_HOUR
const INVITE_MAX_AGE = 24 * ONE_HOUR

const protectedCookie: CookieOptions = {
  httpOnly: true,
  secure: true,
  sameSite: 'lax',
  path: '/'
}

const activeTenantOptions: CookieOptions = {
  ...protectedCookie,
  maxAge: ACTIVE_TENANT_MAX_AGE
}

const inviteCookieOptions: CookieOptions = {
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
    cookieOptions: sessionCookieOptions,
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

export type SessionAnswer = {
  access_token: string
  refresh_token?: string
  expires_in?: number
  token_type?: string
  user?: { id: string }
}

export async function clearSessionCookies(): Promise<void> {
  const store = await cookies()
  for (const cookie of store.getAll()) {
    if (cookie.name.startsWith('sb-')) store.delete(cookie.name)
  }
}

/**
 * Installs the API's session on the writable server client (R1). A session
 * that cannot be installed leaves no cookies behind: the caller hears
 * `unavailable`, never "signed in".
 */
export async function installSession(session: SessionAnswer): Promise<boolean> {
  const supabase = await createWritableSessionClient()
  if (!supabase) return false
  const { error } = await supabase.auth.setSession({
    access_token: session.access_token,
    refresh_token: session.refresh_token,
    expires_in: session.expires_in,
    token_type: session.token_type
    // `user` is not part of a session to install; setSession reads it back
    // from the auth server, which is also what can refuse it.
  } as Parameters<typeof supabase.auth.setSession>[0])
  if (error) {
    logFault('auth_failed', { where: 'account.install-session' }, error)
    await clearSessionCookies()
    return false
  }
  return true
}
