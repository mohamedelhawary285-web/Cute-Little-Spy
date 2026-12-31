import 'server-only'

import type { AuditEntry, AuditLogPage } from '@cute-little-spy/api-client'
import { headers } from 'next/headers'

import { visitorHeaders } from '@/lib/account/visitor'
import { ApiError, fallbackProblem, isProblemDetails } from '@/lib/api/errors'
import { getServerApiContext } from '@/lib/auth/server'
import { getApi } from '@/lib/records/server'

import type { Names } from './audit-detail'
import { toQuery, type AuditFilter } from './audit-text'
import { getAllRegions, getEveryMember } from './server'
import { logCaught } from '@/lib/log'

const isRefused = (cause: unknown) => cause instanceof ApiError && cause.problem.status === 403

/**
 * The first pages of the log, newest first. When only a later page fails, the
 * entries before it are kept, and `failed` says so. A refusal is never kept.
 */
export async function getAudit(
  filter: AuditFilter,
  pages: number,
  timezone: string
): Promise<{ items: AuditEntry[]; more: boolean; failed: boolean }> {
  const api = await getApi()
  if (!api) throw new Error('Nobody is signed in.')
  const query = toQuery(filter, timezone)
  const items: AuditEntry[] = []
  let cursor: string | null = null
  for (let page = 0; page < pages; page++) {
    let next: AuditLogPage
    try {
      next = await api.client.call('read_audit_log_audit_log_get', {
        query: { ...query, limit: '50', ...(cursor ? { cursor } : {}) }
      })
    } catch (cause) {
      logCaught('admin.audit', cause)
      if (!page || isRefused(cause)) throw cause
      return { items, more: true, failed: true }
    }
    items.push(...next.items)
    cursor = next.next_cursor
    if (!cursor) break
  }
  return { items, more: cursor !== null, failed: false }
}

/** The team's members and regions by id. Without them the log is still worth reading. */
export async function getAuditNames(locale: string): Promise<{ people: Names; regions: Names }> {
  const [people, regions] = await Promise.all([
    getEveryMember().then(
      (all) => new Map(all.map((one) => [one.user_id, one.full_name || one.email || ''])),
      () => null
    ),
    getAllRegions().then(
      (all) => new Map(all.map((one) => [one.id, locale === 'ar' ? one.name_ar : one.name_en])),
      () => null
    )
  ])
  return { people, regions }
}

/**
 * Every matching entry as the API's own file, not read here. The generated
 * client reads every answer as JSON, so this asks on its own.
 */
export async function getAuditFile(
  filter: AuditFilter,
  timezone: string
): Promise<ReadableStream<Uint8Array>> {
  const context = await getServerApiContext()
  const token = await context?.getAccessToken()
  const tenantId = context?.getTenantId()
  if (!token || !tenantId) throw new Error('Nobody is signed in.')
  const url = new URL('/audit-log', process.env.API_BASE_URL ?? 'http://localhost:8000')
  url.search = String(new URLSearchParams({ ...toQuery(filter, timezone), format: 'csv' }))
  const reply = await fetch(url, {
    headers: {
      ...visitorHeaders(await headers()),
      authorization: `Bearer ${token}`,
      'x-tenant-id': tenantId
    },
    cache: 'no-store'
  })
  if (!reply.ok) {
    const body: unknown = await reply.json().catch(() => null)
    throw new ApiError(isProblemDetails(body) ? body : fallbackProblem(reply.status))
  }
  if (!reply.body || !reply.headers.get('content-type')?.startsWith('text/csv')) {
    await reply.body?.cancel()
    throw new Error('The answer is not a file.')
  }
  return reply.body
}
