import { createServerClient } from '@supabase/ssr'
import createMiddleware from 'next-intl/middleware'
import { type NextRequest } from 'next/server'

import { routing } from './src/i18n/routing'
import { sessionCookieOptions } from './src/lib/auth/session-cookie'
import { contentPolicy } from './src/lib/public-addresses'

const handleLocale = createMiddleware(routing)

const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL
const SUPABASE_PUBLISHABLE_KEY = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY

/**
 * Account pages (spec 002 T010, R4, R12): a URL may carry an email-link token,
 * and a signed-out page must never be served from a shared cache after
 * sign-out. `/app/**` is `no-store` for the same reason.
 */
const ACCOUNT_PATHS = new Set([
  '/',
  '/sign-in',
  '/forgot-password',
  '/auth/confirm',
  '/reset-password',
  '/invite/accept',
  '/enter',
  '/choose-tenant',
  '/no-tenant',
  '/suspended'
])

function localPath(pathname: string): string {
  for (const locale of routing.locales) {
    if (pathname === `/${locale}`) return '/'
    if (pathname.startsWith(`/${locale}/`)) return pathname.slice(locale.length + 1)
  }
  return pathname
}

/**
 * Session refresh, locale routing, and what a page may load. Nothing else.
 *
 * This file is NOT an authorization boundary (constitution Principle VI): it
 * refreshes the session and routes the locale; it never decides what a user
 * may read. The API is the only place that decides, and it decides from the
 * database on every request.
 *
 * Next.js 16 renamed this file from `middleware.ts` to `proxy.ts`. Its runtime
 * is Node.js and cannot be configured -- the edge runtime is not supported
 * here, which is why the session refresh can reach the JWKS.
 */
export default async function proxy(request: NextRequest) {
  // The locale response is the one that is RETURNED, so the refreshed cookies
  // have to be written onto it. A fresh NextResponse that drops them signs the
  // user out on the next request.
  const response = handleLocale(request)
  response.headers.set('Content-Security-Policy', contentPolicy())

  // The Supabase session is refreshed only where the project is configured.
  // A deployment without the variables has no session to refresh, and the
  // proxy still routes locales.
  if (SUPABASE_URL && SUPABASE_PUBLISHABLE_KEY) {
    const supabase = createServerClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, {
      cookieOptions: sessionCookieOptions,
      cookies: {
        getAll() {
          return request.cookies.getAll()
        },
        setAll(cookiesToSet, headersToSet) {
          // The request carries the refreshed cookies to the handler below.
          for (const { name, value } of cookiesToSet) {
            request.cookies.set(name, value)
          }
          // And the response carries them back to the browser.
          for (const { name, value, options } of cookiesToSet) {
            response.cookies.set(name, value, options)
          }
          // The response that SETS an auth cookie must not be cached. The
          // library hands the headers for exactly this (`Cache-Control:
          // private, no-cache, no-store, must-revalidate, max-age=0`,
          // `Expires: 0`, `Pragma: no-cache`) and the reason is stated in
          // its own types: without them a CDN or reverse proxy can store
          // the response and serve one user's session token to another.
          // Discarding them leaves the response cacheable by default.
          for (const [name, value] of Object.entries(headersToSet ?? {})) {
            response.headers.set(name, value)
          }
        }
      }
    })

    // getClaims() VERIFIES the token against the project's keys. getSession()
    // only reads the cookie and trusts it, so it is never used here: an
    // unverified cookie must not decide who the caller is.
    await supabase.auth.getClaims()
  }

  // Applied last, so the cookie-refresh cache headers above cannot undo it.
  const path = localPath(request.nextUrl.pathname)
  if (ACCOUNT_PATHS.has(path)) {
    response.headers.set('Cache-Control', 'no-store')
    response.headers.set('Referrer-Policy', 'no-referrer')
  } else if (path === '/app' || path.startsWith('/app/')) {
    response.headers.set('Cache-Control', 'no-store')
  }

  return response
}

export const config = {
  // Everything except API routes, Next.js internals and files with an
  // extension (favicon, robots.txt, …). `/healthz` stays outside the locale
  // prefix so the container health check gets a direct 200.
  matcher: '/((?!api|trpc|_next|_vercel|healthz|.*\\..*).*)'
}
