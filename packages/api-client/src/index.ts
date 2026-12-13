/* eslint-disable */
/**
 * GENERATED FILE - do not edit by hand.
 *
 * Source: contracts/openapi.foundation.json
 * Regenerate with: pnpm gen:client
 *
 * A contract change without a regeneration fails the client-drift job.
 */
import {z} from 'zod'

// ---------------------------------------------------------------------------
// Component types
// ---------------------------------------------------------------------------
export type CompanyRef = {
  "archived"?: boolean
  "company_id": string
  "is_own": boolean
  "name": string
}

export type ComparisonFigures = {
  "companies"?: Array<CompanyRef>
  "features"?: Array<FeatureRow>
  "market_share"?: Record<string, MarketShareFigure>
  "presence"?: Record<string, PresenceFigure>
  "prices"?: Record<string, PriceFigure>
}

export type ComparisonResponse = {
  "compute_error"?: string | null
  "computed_at"?: string | null
  "figures"?: ComparisonFigures | null
  "filters"?: Record<string, unknown>
  "record_counts"?: Record<string, unknown>
  "stale_since"?: string | null
  "state": SnapshotState
  "unconvertible_prices"?: number
}

export type DataFreshnessItem = {
  "oldest_computed_at"?: string | null
  "recomputing"?: boolean
}

export type ExecutiveFigures = {
  "approved_records_added": KpiItem
  "competitors_tracked": KpiItem
  "data_freshness": DataFreshnessItem
  "features_lagging": KpiItem
  "features_leading": KpiItem
  "own_price_index": KpiItem
  "own_share_largest_segment": ShareKpiItem
  "own_vs_competitor_locations": LocationsKpiItem
  "review_queue"?: ReviewQueueItem | null
}

export type ExecutiveResponse = {
  "compute_error"?: string | null
  "computed_at"?: string | null
  "figures"?: ExecutiveFigures | null
  "filters"?: Record<string, unknown>
  "record_counts"?: Record<string, unknown>
  "stale_since"?: string | null
  "state": SnapshotState
  "unconvertible_prices"?: number
}

export type FeatureRow = {
  "cells": Record<string, "holds" | "does_not_hold" | "not_known">
  "feature_id": string
  "own_position": "leads" | "lags" | "level"
}

export type HTTPValidationError = {
  "detail"?: Array<ValidationError>
}

export type KpiItem = {
  "link"?: string | null
  "period"?: KpiPeriod | null
  "value"?: number | number | null
}

export type KpiPeriod = {
  "granularity"?: string | null
  "label"?: string | null
  "period_start"?: string | null
}

export type LocationsKpiItem = {
  "competitors"?: number | null
  "link"?: string | null
  "own"?: number | null
  "period"?: KpiPeriod | null
}

export type MarketShareFigure = {
  "approved": boolean
  "share_pct"?: number | null
}

export type PresenceFigure = {
  "includes_descendants"?: boolean
  "locations"?: number
  "region_id"?: string | null
}

export type PriceFigure = {
  "avg"?: number | null
  "currency": string
  "index"?: number | null
  "max"?: number | null
  "min"?: number | null
  "records"?: number
  "unconvertible"?: number
}

export type ReviewQueueItem = {
  "count"?: null
  "href": string
}

export type ShareKpiItem = {
  "link"?: string | null
  "period"?: KpiPeriod | null
  "segment"?: string | null
  "value"?: number | number | null
}

export type SnapshotState = "fresh" | "stale" | "computing"

export type ValidationError = {
  "ctx"?: Record<string, never>
  "input"?: unknown
  "loc": Array<string | number>
  "msg": string
  "type": string
}

// ---------------------------------------------------------------------------
// Component schemas (zod)
// ---------------------------------------------------------------------------

export const companyRefSchema = z.object({
  archived: z.boolean().optional(),
  company_id: z.string().uuid(),
  is_own: z.boolean(),
  name: z.string()
})

export const featureRowSchema = z.object({
  cells: z.record(z.string(), z.enum(["holds", "does_not_hold", "not_known"])),
  feature_id: z.string(),
  own_position: z.enum(["leads", "lags", "level"])
})

export const marketShareFigureSchema = z.object({
  approved: z.boolean(),
  share_pct: z.union([z.number(), z.null()]).optional()
})

export const presenceFigureSchema = z.object({
  includes_descendants: z.boolean().optional(),
  locations: z.number().int().optional(),
  region_id: z.union([z.string().uuid(), z.null()]).optional()
})

export const priceFigureSchema = z.object({
  avg: z.union([z.number(), z.null()]).optional(),
  currency: z.string(),
  index: z.union([z.number(), z.null()]).optional(),
  max: z.union([z.number(), z.null()]).optional(),
  min: z.union([z.number(), z.null()]).optional(),
  records: z.number().int().optional(),
  unconvertible: z.number().int().optional()
})

export const comparisonFiguresSchema = z.object({
  companies: z.array(companyRefSchema).optional(),
  features: z.array(featureRowSchema).optional(),
  market_share: z.record(z.string(), marketShareFigureSchema).optional(),
  presence: z.record(z.string(), presenceFigureSchema).optional(),
  prices: z.record(z.string(), priceFigureSchema).optional()
})

export const snapshotStateSchema = z.enum(["fresh", "stale", "computing"])

export const comparisonResponseSchema = z.object({
  compute_error: z.union([z.string(), z.null()]).optional(),
  computed_at: z.union([z.string().datetime(), z.null()]).optional(),
  figures: z.union([comparisonFiguresSchema, z.null()]).optional(),
  filters: z.record(z.string(), z.unknown()).optional(),
  record_counts: z.record(z.string(), z.unknown()).optional(),
  stale_since: z.union([z.string().datetime(), z.null()]).optional(),
  state: snapshotStateSchema,
  unconvertible_prices: z.number().int().optional()
})

export const dataFreshnessItemSchema = z.object({
  oldest_computed_at: z.union([z.string().datetime(), z.null()]).optional(),
  recomputing: z.boolean().optional()
})

export const kpiPeriodSchema = z.object({
  granularity: z.union([z.string(), z.null()]).optional(),
  label: z.union([z.string(), z.null()]).optional(),
  period_start: z.union([z.string(), z.null()]).optional()
})

export const kpiItemSchema = z.object({
  link: z.union([z.string(), z.null()]).optional(),
  period: z.union([kpiPeriodSchema, z.null()]).optional(),
  value: z.union([z.number(), z.number().int(), z.null()]).optional()
})

export const locationsKpiItemSchema = z.object({
  competitors: z.union([z.number().int(), z.null()]).optional(),
  link: z.union([z.string(), z.null()]).optional(),
  own: z.union([z.number().int(), z.null()]).optional(),
  period: z.union([kpiPeriodSchema, z.null()]).optional()
})

export const reviewQueueItemSchema = z.object({
  count: z.null().optional(),
  href: z.string()
})

export const shareKpiItemSchema = z.object({
  link: z.union([z.string(), z.null()]).optional(),
  period: z.union([kpiPeriodSchema, z.null()]).optional(),
  segment: z.union([z.string(), z.null()]).optional(),
  value: z.union([z.number(), z.number().int(), z.null()]).optional()
})

export const executiveFiguresSchema = z.object({
  approved_records_added: kpiItemSchema,
  competitors_tracked: kpiItemSchema,
  data_freshness: dataFreshnessItemSchema,
  features_lagging: kpiItemSchema,
  features_leading: kpiItemSchema,
  own_price_index: kpiItemSchema,
  own_share_largest_segment: shareKpiItemSchema,
  own_vs_competitor_locations: locationsKpiItemSchema,
  review_queue: z.union([reviewQueueItemSchema, z.null()]).optional()
})

export const executiveResponseSchema = z.object({
  compute_error: z.union([z.string(), z.null()]).optional(),
  computed_at: z.union([z.string().datetime(), z.null()]).optional(),
  figures: z.union([executiveFiguresSchema, z.null()]).optional(),
  filters: z.record(z.string(), z.unknown()).optional(),
  record_counts: z.record(z.string(), z.unknown()).optional(),
  stale_since: z.union([z.string().datetime(), z.null()]).optional(),
  state: snapshotStateSchema,
  unconvertible_prices: z.number().int().optional()
})

export const validationErrorSchema = z.object({
  ctx: z.object({}).optional(),
  input: z.unknown().optional(),
  loc: z.array(z.union([z.string(), z.number().int()])),
  msg: z.string(),
  type: z.string()
})

export const hTTPValidationErrorSchema = z.object({
  detail: z.array(validationErrorSchema).optional()
})

// ---------------------------------------------------------------------------
// Operations
// ---------------------------------------------------------------------------

export interface Operations {
  comparison_analysis_comparison_get: {
    method: 'GET'
    path: '/analysis/comparison'
    contractStatus: 'draft'
    query: {
    "competitor_ids"?: Array<string>
    "granularity": string
    "period_start": string
    "product_category_id"?: string | null
    "project_id"?: string | null
    "region_id"?: string | null
    }
    response: ComparisonResponse
    responseStatus: 200
  }
  executive_dashboard_analysis_dashboard_executive_get: {
    method: 'GET'
    path: '/analysis/dashboard/executive'
    contractStatus: 'draft'
    query: {
    "competitor_ids"?: Array<string>
    "granularity": string
    "period_start": string
    "product_category_id"?: string | null
    "project_id"?: string | null
    "region_id"?: string | null
    }
    response: ExecutiveResponse
    responseStatus: 200
  }
  healthz_healthz_get: {
    method: 'GET'
    path: '/healthz'
    contractStatus: 'stable'
    response: Record<string, string>
    responseStatus: 200
  }
  list_locations_locations_get: {
    method: 'GET'
    path: '/locations'
    contractStatus: 'draft'
    query: {
    "company_id"?: string | null
    "region_id"?: string | null
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  list_prices_prices_get: {
    method: 'GET'
    path: '/prices'
    contractStatus: 'draft'
    query: {
    "company_id"?: string | null
    "granularity"?: string
    "period_start"?: string | null
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  read_location_locations__location_id__get: {
    method: 'GET'
    path: '/locations/{location_id}'
    contractStatus: 'draft'
    pathParams: {
    "location_id": string
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  read_price_prices__price_id__get: {
    method: 'GET'
    path: '/prices/{price_id}'
    contractStatus: 'draft'
    pathParams: {
    "price_id": string
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  read_tenant_tenant_get: {
    method: 'GET'
    path: '/tenant'
    contractStatus: 'stable'
    response: Record<string, unknown>
    responseStatus: 200
  }
  readyz_readyz_get: {
    method: 'GET'
    path: '/readyz'
    contractStatus: 'stable'
    response: Record<string, string>
    responseStatus: 200
  }
}

export type OperationId = keyof Operations

/**
 * The request arguments of one operation, DERIVED from `Operations[K]` rather
 * than restated by hand. A query parameter the contract does not declare, or
 * one with the wrong type, is a compile error at the call site instead of a
 * value the API silently ignores.
 *
 * `headers` is the one field that is not the contract's alone: the declared
 * headers keep their types through the intersection, and any further header
 * (an Authorization bearer, a request id) is still accepted.
 */
export type OperationInit<K extends OperationId> = Omit<Operations[K],
  'method' | 'path' | 'contractStatus' | 'response' | 'responseStatus'> & {
  headers?: Record<string, string>
}

export const operationPaths = {
  comparison_analysis_comparison_get: {method: 'GET', path: '/analysis/comparison'},
  executive_dashboard_analysis_dashboard_executive_get: {method: 'GET', path: '/analysis/dashboard/executive'},
  healthz_healthz_get: {method: 'GET', path: '/healthz'},
  list_locations_locations_get: {method: 'GET', path: '/locations'},
  list_prices_prices_get: {method: 'GET', path: '/prices'},
  read_location_locations__location_id__get: {method: 'GET', path: '/locations/{location_id}'},
  read_price_prices__price_id__get: {method: 'GET', path: '/prices/{price_id}'},
  read_tenant_tenant_get: {method: 'GET', path: '/tenant'},
  readyz_readyz_get: {method: 'GET', path: '/readyz'},
} as const satisfies Record<OperationId, {method: string; path: string}>

// ---------------------------------------------------------------------------
// The client
// ---------------------------------------------------------------------------

/**
 * A non-2xx answer from the API. The body is handed over untouched: turning a
 * `problem+json` body into a typed error belongs to the wrapper in
 * `apps/web/src/lib/api/`, which owns that concern and nothing else.
 */
export class ApiHttpError extends Error {
  constructor(
    readonly status: number,
    readonly body: unknown
  ) {
    super(`The API answered ${status}`)
    this.name = 'ApiHttpError'
  }
}

export type ApiClientOptions = {
  baseUrl: string
  fetch?: typeof globalThis.fetch
  headers?: Record<string, string>
}

export class ApiClient {
  readonly #options: ApiClientOptions

  constructor(options: ApiClientOptions) {
    this.#options = options
  }

  async call<K extends OperationId>(
    operation: K,
    init?: OperationInit<K>,
  ): Promise<Operations[K]['response']> {
    const spec = operationPaths[operation]
    const fetchImpl = this.#options.fetch ?? globalThis.fetch

    // The public signature is typed by the contract; the body works with a
    // widened view of it, because Operations[K] stays unresolved while K is
    // generic and its fields cannot be indexed yet.
    const args = init as {
      query?: Record<string, unknown>
      pathParams?: Record<string, unknown>
      body?: unknown
      headers?: Record<string, string>
    } | undefined

    let path: string = spec.path
    for (const [key, value] of Object.entries(args?.pathParams ?? {})) {
      path = path.replace(`{${key}}`, encodeURIComponent(String(value)))
    }

    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(args?.query ?? {})) {
      if (value === undefined || value === null) continue
      if (Array.isArray(value)) {
        for (const item of value) params.append(key, String(item))
      } else {
        params.append(key, String(value))
      }
    }
    const search = params.toString()

    const headers: Record<string, string> = {
      Accept: 'application/json',
      ...this.#options.headers,
      ...args?.headers
    }

    if (args?.body !== undefined) headers['Content-Type'] = 'application/json'

    const response = await fetchImpl(
      `${this.#options.baseUrl}${path}${search ? `?${search}` : ''}`,
      {
        method: spec.method,
        headers,
        body: args?.body === undefined ? undefined : JSON.stringify(args.body)
      }
    )

    if (!response.ok) {
      let body: unknown = null
      try {
        body = await response.json()
      } catch {
        // A body that is not JSON is still an answer; it is handed over as null.
      }
      throw new ApiHttpError(response.status, body)
    }

    if (response.status === 204) return undefined as unknown as Operations[K]['response']
    return (await response.json()) as Operations[K]['response']
  }
}
