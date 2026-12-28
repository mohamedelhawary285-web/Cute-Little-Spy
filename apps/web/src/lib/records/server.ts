import 'server-only'

import type {
  AssignmentOut,
  Campaign,
  CompanyPage,
  ComparisonResponse,
  Location,
  MarketSummary,
  PriceChangePage,
  Product,
  Promotion,
  RegionPage,
  StoreImage,
  StoreImagePage
} from '@cute-little-spy/api-client'
import { headers } from 'next/headers'
import { cache } from 'react'

import { visitorHeaders } from '@/lib/account/visitor'
import { createApiClient } from '@/lib/api/client'
import { ApiError } from '@/lib/api/errors'
import { asRole, type Role } from '@/lib/admin/access'
import { getServerApiContext } from '@/lib/auth/server'

import type { Choice, Company, Region } from './types'

/** The API as the signed-in user, or null when nobody is signed in. */
export const getApi = cache(async () => {
  const context = await getServerApiContext()
  if (!context) return null
  const incoming = await headers()
  return {
    tenantId: context.getTenantId(),
    client: createApiClient({
      baseUrl: process.env.API_BASE_URL ?? 'http://localhost:8000',
      getAccessToken: context.getAccessToken,
      getTenantId: context.getTenantId,
      getVisitorHeaders: () => visitorHeaders(incoming)
    })
  }
})

export type Access = {
  /** Owner, Admin or Analyst: may add and change records. */
  canEdit: boolean
  /** Owner or Admin: may remove an approved record. */
  canRemoveApproved: boolean
  /** Everyone but a Field Supervisor: may read campaigns and offers (D66). */
  canAnalyse: boolean
  /** The role in the active tenant, or null when it could not be read. */
  role: Role | null
  /** The role in the active tenant is Field Supervisor (spec 002 T030). */
  isFieldSupervisor: boolean
  /**
   * The active tenant is one the person may still use (spec 002 T031), or
   * null when the memberships could not be read — unknown is not "none".
   */
  usableTenant: boolean | null
  /** The person's own name, when they gave one. */
  name: string | null
  /** The signed-in person's own id, as `/me` gives it, or null when unread. */
  userId: string | null
}

/**
 * What the signed-in user may be OFFERED. The API decides every request on its
 * own; this only keeps a control that would be refused off the page. When the
 * role cannot be read, nothing is offered.
 */
export const getAccess = cache(async (): Promise<Access> => {
  const api = await getApi()
  let role: unknown = null
  let usableTenant: boolean | null = null
  let name: string | null = null
  let userId: string | null = null
  try {
    const me = await api?.client.call('read_me_me_get')
    const memberships = Array.isArray(me?.memberships) ? me.memberships : []
    role = memberships.find((m) => m?.tenant_id === api?.tenantId)?.role
    if (typeof me?.full_name === 'string') name = me.full_name
    if (typeof me?.user_id === 'string' && me.user_id) userId = me.user_id
    if (api) {
      usableTenant = memberships.some(
        (m) => m?.tenant_id === api.tenantId && (m.tenant_status ?? 'active') === 'active'
      )
    }
  } catch {
    // Read only: see above.
  }
  return {
    canEdit: role === 'owner' || role === 'admin' || role === 'analyst',
    canRemoveApproved: role === 'owner' || role === 'admin',
    canAnalyse: ['owner', 'admin', 'analyst', 'viewer'].includes(role as string),
    role: asRole(role),
    isFieldSupervisor: role === 'field_supervisor',
    usableTenant,
    name,
    userId
  }
})

/** The customer's settings, for the first values of a form. The name is null when unread. */
export const getTenant = cache(async () => {
  const api = await getApi()
  let tenant: Record<string, unknown> = {}
  try {
    tenant = (await api?.client.call('read_tenant_tenant_get')) ?? {}
  } catch {
    // The defaults below are the database's own.
  }
  return {
    name: typeof tenant.name === 'string' && tenant.name ? tenant.name : null,
    defaultLocale: tenant.default_locale === 'ar' ? ('ar' as const) : ('en' as const),
    country: typeof tenant.country === 'string' ? tenant.country : 'SA',
    currency: typeof tenant.base_currency === 'string' ? tenant.base_currency : 'SAR',
    timezone: typeof tenant.timezone === 'string' ? tenant.timezone : 'Asia/Riyadh'
  }
})

/** All the rows of a list the API gives in pages. */
async function everyPage<T>(
  read: (query: {
    limit: number
    cursor?: string
  }) => Promise<{ items: T[]; next_cursor: string | null }>
): Promise<T[]> {
  const found: T[] = []
  const seen = new Set<string>()
  let cursor: string | null = null
  do {
    const page: { items: T[]; next_cursor: string | null } = await read({
      limit: 200,
      ...(cursor ? { cursor } : {})
    })
    found.push(...page.items)
    cursor = page.next_cursor
    // A server that repeats a cursor must not hold the page forever.
  } while (cursor && !seen.has(cursor) && seen.add(cursor))
  return found
}

/** Every approved company that is not archived, ours first. */
export const getCompanies = cache(async (): Promise<Company[]> => {
  const api = await getApi()
  if (!api) return []
  let found: Company[]
  try {
    const companies = await everyPage<CompanyPage['items'][number]>((query) =>
      api.client.call('list_companies_companies_get', { query: { ...query, approved_only: true } })
    )
    found = companies.map((c) => ({ id: c.id, name: c.name, isOwn: c.kind === 'own' }))
  } catch {
    // The page still works without the list of companies.
    return []
  }
  return found.sort((a, b) => Number(b.isOwn) - Number(a.isOwn) || a.name.localeCompare(b.name))
})

/** The regions given to a Field Supervisor: the API returns their own rows only (R15). */
export async function getMyAssignments(): Promise<AssignmentOut[]> {
  const api = await getApi()
  if (!api) return []
  return everyPage<AssignmentOut>((query) =>
    api.client.call('list_assignments_assignments_get', { query })
  )
}

/** Competitors an editor added that nobody has approved yet. */
export async function getWaitingCompanies(): Promise<
  Array<{ id: string; name: string; state: string }>
> {
  const api = await getApi()
  if (!api) return []
  try {
    const companies = await everyPage<CompanyPage['items'][number]>((query) =>
      api.client.call('list_companies_companies_get', { query })
    )
    return companies
      .filter((c) => c.kind === 'competitor' && !c.archived_at && c.review_state !== 'approved')
      .map((c) => ({ id: c.id, name: c.name, state: c.review_state }))
  } catch {
    // The page still works without them.
    return []
  }
}

/** The dashboard's figures for the month that starts on this day (US14). */
export async function getMarket(month: string): Promise<MarketSummary> {
  const api = (await getApi())!
  return api.client.call('market_summary_market_summary_get', { query: { month } })
}

/** The records behind the dashboard's price changes. */
export async function getPriceChanges(month: string, cursor?: string): Promise<PriceChangePage> {
  const api = (await getApi())!
  return api.client.call('list_price_changes_price_changes_get', {
    query: { month, ...(cursor ? { cursor } : {}) }
  })
}

/** Everyone's price index in a month, or null when it could not be read. */
export async function getComparison(
  month: string,
  competitors: string[]
): Promise<ComparisonResponse | null> {
  const api = (await getApi())!
  try {
    return await api.client.call('comparison_analysis_comparison_get', {
      query: { competitor_ids: competitors, granularity: 'month', period_start: month }
    })
  } catch {
    // The rest of the dashboard does not depend on it.
    return null
  }
}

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

/** The areas a branch can be in, or null when they could not be read. */
export const getRegions = cache(async (locale: string): Promise<Region[] | null> => {
  const api = await getApi()
  if (!api) return null
  try {
    const regions = await everyPage<RegionPage['items'][number]>((query) =>
      api.client.call('list_regions_regions_get', { query })
    )
    return regions
      .map((r) => ({
        id: r.id,
        name: locale === 'ar' ? r.name_ar : r.name_en,
        country: r.country
      }))
      .sort((a, b) => a.name.localeCompare(b.name, locale))
  } catch {
    return null
  }
})

/** The region of each branch of a company, for the form that changes one. */
export async function getBranchRegions(companyId: string): Promise<Record<string, string>> {
  const api = await getApi()
  if (!api) return {}
  try {
    const rows = await everyPage<Location>(
      (query) =>
        api.client.call('list_locations_locations_get', {
          query: { ...query, company_id: companyId, review_state: 'any' }
        }) as Promise<{ items: Location[]; next_cursor: string | null }>
    )
    return Object.fromEntries(rows.map((r) => [r.id, r.region_id]))
  } catch {
    return {}
  }
}

const latestFirst = (a: Campaign | Promotion, b: Campaign | Promotion) =>
  b.starts_on.localeCompare(a.starts_on) || a.id.localeCompare(b.id)

/** A company's campaigns, latest start first. A Viewer gets approved ones. */
export async function getCampaigns(companyId: string): Promise<Campaign[]> {
  const api = await getApi()
  if (!api) return []
  const rows = await everyPage<Campaign>((query) =>
    api.client.call('list_campaigns_campaigns_get', { query: { ...query, company_id: companyId } })
  )
  return rows.sort(latestFirst)
}

/** The offers of a company, latest start first. */
export async function getOffers(companyId: string): Promise<Promotion[]> {
  const api = await getApi()
  if (!api) return []
  const rows = await everyPage<Promotion>((query) =>
    api.client.call('list_promotions_promotions_get', {
      query: { ...query, company_id: companyId }
    })
  )
  return rows.sort(latestFirst)
}

/**
 * The products and branches an offer of this company can name. Only names: a
 * page that cannot read them still shows the offers.
 */
export async function getOfferSubjects(
  companyId: string,
  editor: boolean
): Promise<{ products: Choice[]; branches: Choice[] }> {
  const api = await getApi()
  if (!api) return { products: [], branches: [] }
  const byName = (rows: Choice[]) =>
    rows.map(({ id, name }) => ({ id, name })).sort((a, b) => a.name.localeCompare(b.name))
  const [products, branches] = await Promise.all([
    everyPage<Product>((query) =>
      api.client.call('list_products_products_get', { query: { ...query, company_id: companyId } })
    ).catch(() => []),
    everyPage<Location>(
      (query) =>
        api.client.call('list_locations_locations_get', {
          query: { ...query, company_id: companyId, ...(editor ? { review_state: 'any' } : {}) }
        }) as Promise<{ items: Location[]; next_cursor: string | null }>
    ).catch(() => [])
  ])
  return { products: byName(products), branches: byName(branches) }
}

/**
 * The pictures of one branch, one product or a whole company, newest first by
 * the day they were taken. The API leaves out what this user may not see.
 */
export async function getPictures(
  of: { location_id: string } | { product_id: string } | { company_id: string }
): Promise<StoreImage[]> {
  const api = await getApi()
  if (!api) return []
  const rows = await everyPage<StoreImage>(
    (query) =>
      api.client.call('list_store_images_store_images_get', {
        query: { ...query, ...of }
      }) as Promise<StoreImagePage>
  )
  const day = (p: StoreImage) => p.taken_on ?? p.created_at.slice(0, 10)
  return rows.sort(
    (a, b) => day(b).localeCompare(day(a)) || b.created_at.localeCompare(a.created_at)
  )
}
