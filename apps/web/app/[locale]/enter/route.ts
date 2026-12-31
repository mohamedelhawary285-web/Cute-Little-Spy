import { redirect } from 'next/navigation'
import { type NextRequest } from 'next/server'

import { chooseEntry } from '@/lib/account/enter'
import { getMe } from '@/lib/account/me'
import { safeNextPath } from '@/lib/account/next-path'
import { clearActiveTenant, readActiveTenant, writeActiveTenant } from '@/lib/account/session'
import { getServerApiContext } from '@/lib/auth/server'

/**
 * The door into the app (spec 002 T026; R12): no page of its own. It reads the
 * memberships, sets the `active-tenant` cookie for the chosen team and
 * redirects, by the rules of `chooseEntry`. `?tenant=` is the team pressed on
 * the choice page; it counts only while the person may use it.
 *
 * Every address is a path: behind a proxy the server does not know its own
 * public address, so an absolute one could lead to an internal host.
 */
export async function GET(request: NextRequest, ctx: RouteContext<'/[locale]/enter'>) {
  // After a Server Action's redirect Next fetches this address itself, follows
  // it to the end and shows that page as `/enter`, without the cookie set here.
  // An answer that is not a page makes the browser come here on its own.
  if (request.headers.has('rsc')) return new Response(null, { status: 204 })

  const { locale } = await ctx.params
  const next = request.nextUrl.searchParams.get('next')
  const wanted = safeNextPath(next, locale)

  if (!(await getServerApiContext())) {
    redirect(`/${locale}/sign-in${next ? `?next=${encodeURIComponent(wanted)}` : ''}`)
  }
  const me = await getMe()
  // Signed in, but the teams could not be read. Sending the person back to
  // sign-in would look like a refusal; the app says that it did not load.
  if (!me) redirect(wanted)

  const chosen = request.nextUrl.searchParams.get('tenant')
  const remembered = chosen ?? (await readActiveTenant())
  const entry = chooseEntry({ memberships: me.memberships, remembered, next, locale })
  if (entry.tenantId) await writeActiveTenant(entry.tenantId)
  else await clearActiveTenant()
  redirect(entry.path)
}
