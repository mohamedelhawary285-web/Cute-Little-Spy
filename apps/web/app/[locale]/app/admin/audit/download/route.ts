import { notFound } from 'next/navigation'
import type { NextRequest } from 'next/server'

import { canRead } from '@/lib/admin/access'
import { getAuditFile } from '@/lib/admin/audit'
import { dayOf, downloadFailedHref, readFilter } from '@/lib/admin/audit-text'
import { ApiError } from '@/lib/api/errors'
import { getAccess, getTenant } from '@/lib/records/server'
import { logCaught } from '@/lib/log'

const PRIVATE = { 'cache-control': 'private, no-store' }

/**
 * The activity log as a file (spec 002 T095; FR-043): every entry of the
 * filter in the address. No layout guards a route handler, so the role and the
 * team are read here again, before the log is asked for.
 */
export async function GET(
  request: NextRequest,
  ctx: RouteContext<'/[locale]/app/admin/audit/download'>
) {
  const { locale } = await ctx.params
  const access = await getAccess()
  // A role that could not be read is not a refusal, but there is no file either.
  const known = access.usableTenant !== null
  if (known && !(access.usableTenant && canRead(access.role, 'audit'))) notFound()

  const { searchParams } = request.nextUrl
  const all = (name: string) => searchParams.getAll(name)
  const one = (name: string) => (all(name).length > 1 ? all(name) : all(name)[0])
  const filter = readFilter({ action: one('action'), from: one('from'), to: one('to') })
  // A path, never an absolute address, and only from what was read above.
  const back = () =>
    new Response(null, {
      status: 303,
      headers: { ...PRIVATE, location: `/${locale}${downloadFailedHref(filter)}` }
    })
  if (!known || filter.problem) return back()

  const tenant = await getTenant()
  // Without the team's timezone the days of the filter would be a guess.
  if (!tenant.name) return back()

  let file: ReadableStream<Uint8Array>
  try {
    file = await getAuditFile(filter, tenant.timezone)
  } catch (cause) {
    logCaught('admin.audit-download', cause)
    // The role was taken away since: the same answer as without it.
    if (cause instanceof ApiError && cause.problem.status === 403) notFound()
    return back()
  }
  const day = dayOf(new Date().toISOString(), tenant.timezone)
  return new Response(file, {
    headers: {
      ...PRIVATE,
      'content-type': 'text/csv; charset=utf-8',
      'content-disposition': `attachment; filename="activity-log-${day}.csv"`,
      'x-content-type-options': 'nosniff'
    }
  })
}
