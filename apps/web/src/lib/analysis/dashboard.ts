import type { Granularity } from './periods'

export type DashboardState = 'fresh' | 'stale' | 'computing'

export type DashboardPeriod = {
  granularity?: Granularity
  period_start?: string
  /** The printable form the API sends with it: `2026-12`, `2026-Q4`, `2026`. */
  label?: string
}

export type DashboardValueKpi = {
  value: number | null
  period?: DashboardPeriod
  link?: string
}

export type DashboardShareKpi = {
  value: number | null
  segment: string | null
  /** True when no segment share exists and the figure is the overall share
   * (data-model §10) -- the tile must label it as such. */
  overall?: boolean
  period?: DashboardPeriod
  link?: string
}

export type DashboardLocationsKpi = {
  own: number | null
  competitors: number | null
  period?: DashboardPeriod
  link?: string
}

export type DashboardReviewQueue = {
  href: string
  count: null
}

export type DashboardFreshnessKpi = {
  oldest_computed_at: string | null
  recomputing: boolean
}

export type DashboardFigures = {
  competitors_tracked?: DashboardValueKpi
  approved_records_added?: DashboardValueKpi
  own_price_index?: DashboardValueKpi
  features_leading?: DashboardValueKpi
  features_lagging?: DashboardValueKpi
  own_share_largest_segment?: DashboardShareKpi
  own_vs_competitor_locations?: DashboardLocationsKpi
  review_queue?: DashboardReviewQueue
  data_freshness?: DashboardFreshnessKpi
}

export type ExecutiveDashboardResponse = {
  state: DashboardState
  computed_at?: string | null
  stale_since?: string | null
  filters?: Record<string, unknown>
  figures?: DashboardFigures | null
  record_counts?: Record<string, unknown>
  unconvertible_prices?: number
  compute_error?: string | null
}

export function isDashboardState(value: unknown): value is DashboardState {
  return value === 'fresh' || value === 'stale' || value === 'computing'
}

export function normalizeDashboardResponse(value: unknown): ExecutiveDashboardResponse {
  if (typeof value !== 'object' || value === null) {
    return { state: 'computing', figures: null, computed_at: null }
  }
  const record = value as Record<string, unknown>
  const state = isDashboardState(record.state) ? record.state : 'computing'
  return {
    state,
    computed_at: typeof record.computed_at === 'string' ? record.computed_at : null,
    stale_since: typeof record.stale_since === 'string' ? record.stale_since : null,
    filters:
      typeof record.filters === 'object' && record.filters !== null
        ? (record.filters as Record<string, unknown>)
        : {},
    figures:
      typeof record.figures === 'object' && record.figures !== null
        ? (record.figures as DashboardFigures)
        : null,
    record_counts:
      typeof record.record_counts === 'object' && record.record_counts !== null
        ? (record.record_counts as Record<string, unknown>)
        : {},
    unconvertible_prices:
      typeof record.unconvertible_prices === 'number' ? record.unconvertible_prices : 0,
    compute_error: typeof record.compute_error === 'string' ? record.compute_error : null
  }
}
