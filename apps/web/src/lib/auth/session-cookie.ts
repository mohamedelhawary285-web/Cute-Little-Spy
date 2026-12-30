import type { CookieOptions } from '@supabase/ssr'

/**
 * How the session is kept (`docs/architecture/security.md` §7). The library
 * lets scripts read its cookies, for apps that sign in inside the browser. Here
 * only the server uses them, so a script that gets into a page must not.
 * Everything that WRITES the session passes this: `proxy.ts` and
 * `lib/account/session.ts`.
 */
export const sessionCookieOptions: CookieOptions = {
  httpOnly: true,
  secure: true,
  sameSite: 'lax',
  path: '/'
}
