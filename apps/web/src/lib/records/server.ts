import 'server-only'

import type { CompanyPage } from '@cute-little-spy/api-client'
import { cache } from 'react'

import { createApiClient } from '@/lib/api/client'
import { ApiError } from '@/lib/api/errors'
import { getServerApiContext } from '@/lib/auth/server'

import type { Company } from './types'

/** The API as the signed-in user, or null when nobody is signed in. */
export const getApi = cache(async () => {
  const context = await getServerApiContext()
  if (!context) return null
  return {
    tenantId: context.getTenantId(),
    client: createApiClient({
      baseUrl: process.env.API_BASE_URL ?? 'http://localhost:8000',
      getAccessToken: context.getAccessToken,
      getTenantId: context.getTenantId
    })
  }
})

export type Access = {
  /** Owner, Admin or Analyst: may add and change records. */
  canEdit: boolean
  /** Owner or Admin: may remove an approved record. */
  canRemoveApproved: boolean
}

/**
 * What the signed-in user may be OFFERED. The API decides every request on its
 * own; this only keeps a control that would be refused off the page. When the
 * role cannot be read, nothing is offered.
 */
export const getAccess = cache(async (): Promise<Access> => {
  const api = await getApi()
  let role: unknown = null
  try {
    const me = await api?.client.call('read_me_me_get')
    const memberships = Array.isArray(me?.memberships) ? me.memberships : []
    role = memberships.find((m) => m?.tenant_id === api?.tenantId)?.role
  } catch {
    // Read only: see above.
  }
  return {
    canEdit: role === 'owner' || role === 'admin' || role === 'analyst',
    canRemoveApproved: role === 'owner' || role === 'admin'
  }
})

/** The customer's currency and timezone, for the first values of a form. */
export const getTenant = cache(async () => {
  const api = await getApi()
  let tenant: Record<string, unknown> = {}
  try {
    tenant = (await api?.client.call('read_tenant_tenant_get')) ?? {}
  } catch {
    // The defaults below are the database's own.
  }
  return {
    currency: typeof tenant.base_currency === 'string' ? tenant.base_currency : 'SAR',
    timezone: typeof tenant.timezone === 'string' ? tenant.timezone : 'Asia/Riyadh'
  }
})

/** Every approved company that is not archived, ours first. */
export const getCompanies = cache(async (): Promise<Company[]> => {
  const api = await getApi()
  if (!api) return []
  const found: Company[] = []
  const seen = new Set<string>()
  let cursor: string | null = null
  try {
    do {
      const page: CompanyPage = await api.client.call('list_companies_companies_get', {
        query: { approved_only: true, limit: 200, ...(cursor ? { cursor } : {}) }
      })
      found.push(...page.items.map((c) => ({ id: c.id, name: c.name, isOwn: c.kind === 'own' })))
      cursor = page.next_cursor
      // A server that repeats a cursor must not hold the page forever.
    } while (cursor && !seen.has(cursor) && seen.add(cursor))
  } catch {
    // The page still works without the list of companies.
    return []
  }
  return found.sort((a, b) => Number(b.isOwn) - Number(a.isOwn) || a.name.localeCompare(b.name))
})

/** One company, or null when it is unknown, archived or not this customer's. */
export const getCompany = cache(async (id: string): Promise<Company | null> => {
  const api = await getApi()
  if (!api) return null
  try {
    const company = await api.client.call('read_company_companies__id__get', { pathParams: { id } })
    if (company.archived_at) return null
    return { id: company.id, name: company.name, isOwn: company.kind === 'own' }
  } catch (cause) {
    if (cause instanceof ApiError && cause.problem.status === 404) return null
    throw cause
  }
})
