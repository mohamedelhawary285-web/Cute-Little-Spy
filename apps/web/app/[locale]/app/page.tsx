import { getTranslations, setRequestLocale } from 'next-intl/server'

import { ActiveFilters } from '@/components/analysis/active-filters'
import {
  ComparisonFilters,
  type FilterCompanyOption,
  type FilterSelectOption,
  type FilterValues,
  type Granularity
} from '@/components/analysis/comparison-filters'
import { KpiTile } from '@/components/analysis/kpi-tile'
import { SnapshotStateBanner, type SnapshotBannerState } from '@/components/analysis/snapshot-state'
import { MAX_COMPETITORS, periodStarts } from '@/lib/analysis/periods'
import { loadAllCategories } from '@/lib/analysis/categories'
import { createApiClient } from '@/lib/api/client'
import { ApiError } from '@/lib/api/errors'
import {
  normalizeDashboardResponse,
  type ExecutiveDashboardResponse
} from '@/lib/analysis/dashboard'
import { getServerApiContext } from '@/lib/auth/server'

const UUID_PATTERN = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i

type SearchInput = Record<string, string | string[] | undefined>

function normalizeIds(value: string | string[] | undefined): string[] {
  const raw = Array.isArray(value) ? value : typeof value === 'string' ? [value] : []
  const seen = new Set<string>()
  for (const entry of raw) {
    if (UUID_PATTERN.test(entry)) seen.add(entry)
  }
  return [...seen]
}

function normalizeGranularity(value: string | undefined): Granularity {
  return value === 'quarter' || value === 'year' ? value : 'month'
}

function normalizeOptionalId(value: string | string[] | undefined): string | null {
  const raw = Array.isArray(value) ? value[0] : value
  return typeof raw === 'string' && UUID_PATTERN.test(raw) ? raw : null
}

function formatDateTime(locale: string, iso: string): string {
  return new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(iso)
  )
}

function formatNumber(locale: string, value: number): string {
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 2 }).format(value)
}

function formatPercent(locale: string, value: number): string {
  // Share values are expressed as a percentage number in the API examples; format as a plain number with locale.
  // Use percent style only when clearly a ratio.
  const ratio = value > 0 && value <= 1 ? value : value / 100
  return new Intl.NumberFormat(locale, { style: 'percent', maximumFractionDigits: 1 }).format(ratio)
}

function formatAge(locale: string, iso: string): string {
  const ms = Date.now() - new Date(iso).getTime()
  const minutes = Math.round(ms / 60000)
  const rtf = new Intl.RelativeTimeFormat(locale, { numeric: 'auto' })
  if (Math.abs(minutes) < 60) return rtf.format(-minutes, 'minute')
  const hours = Math.round(minutes / 60)
  if (Math.abs(hours) < 24) return rtf.format(-hours, 'hour')
  const days = Math.round(hours / 24)
  return rtf.format(-days, 'day')
}

export default async function DashboardPage({ params, searchParams }: PageProps<'/[locale]/app'>) {
  const { locale } = await params
  const search: SearchInput = await searchParams
  setRequestLocale(locale)

  const t = await getTranslations({ locale, namespace: 'Dashboard' })
  const tc = await getTranslations({ locale, namespace: 'Comparison' })

  const granularity = normalizeGranularity(
    typeof search.granularity === 'string' ? search.granularity : undefined
  )
  const periodStart =
    typeof search.period_start === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(search.period_start)
      ? search.period_start
      : (periodStarts(granularity, new Date(), 1)[0] ?? '')

  const filters: FilterValues = {
    competitorIds: normalizeIds(search.competitor_ids),
    granularity,
    periodStart,
    regionId: normalizeOptionalId(search.region_id),
    productCategoryId: normalizeOptionalId(search.product_category_id),
    projectId: normalizeOptionalId(search.project_id)
  }

  const context = await getServerApiContext()
  let response: ExecutiveDashboardResponse | null = null
  let loadError: string | null = null

  if (!context) {
    return (
      <main className="mx-auto flex max-w-6xl flex-col gap-lg px-xl py-lg">
        <h1 className="text-2xl font-semibold tracking-tight">{t('title')}</h1>
        <p className="text-base text-muted-foreground">{t('signedOut')}</p>
        <p className="text-sm text-muted-foreground">{t('signedOutHint')}</p>
      </main>
    )
  }

  let comparisonCompanies: FilterCompanyOption[] = []
  // spec 015 T019: the category control's options come from
  // GET /product-categories, every page of it; a failed fetch leaves the list
  // empty rather than failing the screen.
  let categories: FilterSelectOption[] = []
  try {
    const client = createApiClient({
      baseUrl: process.env.API_BASE_URL ?? 'http://localhost:8000',
      getAccessToken: context.getAccessToken,
      getTenantId: context.getTenantId
    })
    categories = await loadAllCategories(client)
    const [rawDashboard, rawComparison] = await Promise.all([
      client.call('executive_dashboard_analysis_dashboard_executive_get', {
        query: {
          competitor_ids: filters.competitorIds,
          granularity: filters.granularity,
          period_start: filters.periodStart,
          region_id: filters.regionId,
          product_category_id: filters.productCategoryId,
          project_id: filters.projectId
        }
      }),
      client
        .call('comparison_analysis_comparison_get', {
          query: {
            competitor_ids: filters.competitorIds,
            granularity: filters.granularity,
            period_start: filters.periodStart,
            region_id: filters.regionId,
            product_category_id: filters.productCategoryId,
            project_id: filters.projectId
          }
        })
        .catch(() => null)
    ])
    response = normalizeDashboardResponse(rawDashboard)
    const companiesRaw = (rawComparison?.figures?.companies ?? []) as Array<{
      company_id: string
      name: string
      is_own: boolean
      archived?: boolean
    }>
    comparisonCompanies = companiesRaw.map((company) => ({
      id: company.company_id,
      name: company.name,
      isOwn: company.is_own,
      archived: company.archived ?? false
    }))
  } catch (cause) {
    const problem = cause instanceof ApiError ? cause.problem : null
    loadError = problem?.detail ?? problem?.title ?? t('loadFailed')
  }

  const hasFigures = response !== null && response.figures !== null
  const isComputing = !loadError && response?.state === 'computing'
  const bannerState: SnapshotBannerState = loadError
    ? 'fresh'
    : response === null
      ? 'computing'
      : response.state === 'computing'
        ? 'computing'
        : response.state === 'stale'
          ? response.compute_error
            ? 'stale_error'
            : 'stale'
          : 'fresh'

  const computedAtText =
    response?.computed_at != null
      ? t('asOf', { time: formatDateTime(locale, response.computed_at) })
      : null
  const granularityLabels: Record<Granularity, string> = {
    month: tc('filters.month'),
    quarter: tc('filters.quarter'),
    year: tc('filters.year')
  }
  const activeFilters = [
    {
      label: tc('filters.competitors'),
      value: tc('statement.competitors', { count: filters.competitorIds.length })
    },
    {
      label: tc('filters.periodStart'),
      value: `${granularityLabels[filters.granularity]} / ${filters.periodStart}`
    },
    { label: tc('filters.region'), value: filters.regionId ?? tc('filters.allRegions') },
    {
      label: tc('filters.category'),
      value: filters.productCategoryId ?? tc('filters.allCategories')
    },
    { label: tc('filters.project'), value: filters.projectId ?? tc('filters.noProject') }
  ]

  const figures = response?.figures ?? null
  const query = new URLSearchParams()
  for (const id of filters.competitorIds) query.append('competitor_ids', id)
  query.set('granularity', filters.granularity)
  query.set('period_start', filters.periodStart)
  if (filters.regionId) query.set('region_id', filters.regionId)
  if (filters.productCategoryId) query.set('product_category_id', filters.productCategoryId)
  if (filters.projectId) query.set('project_id', filters.projectId)
  const comparisonHref = `/app/comparison?${query.toString()}`
  const companies: FilterCompanyOption[] = comparisonCompanies
  const freshness = figures?.data_freshness
  const freshnessValue = freshness?.oldest_computed_at
    ? t('freshnessAge', { age: formatAge(locale, freshness.oldest_computed_at) })
    : null
  const freshnessNote = freshness?.recomputing
    ? t('freshnessRecomputing')
    : freshness?.oldest_computed_at
      ? t('freshnessCurrent')
      : null
  // FR-015 / ui-contract §5: every market tile carries its period and the
  // dashboard's "as of" time. The eight share one period -- the filter
  // set's -- so it is read off the first value KPI the API attaches it to.
  // The freshness KPI is a time itself and arrives without a period.
  const periodLabel = figures?.competitors_tracked?.period?.label ?? null
  const periodText = periodLabel ? t('tilePeriod', { period: periodLabel }) : null

  function withFilterSet(href: string | undefined, fallback: string): string {
    const base = href ?? fallback
    const [pathPart, existingQuery = ''] = base.split('?')
    const path = pathPart || base
    const merged = new URLSearchParams(existingQuery)
    // Carry the active filter set so drill-through preserves provenance (FR-002/FR-011).
    for (const id of filters.competitorIds) {
      if (!merged.getAll('competitor_ids').includes(id)) merged.append('competitor_ids', id)
    }
    if (!merged.has('granularity')) merged.set('granularity', filters.granularity)
    if (!merged.has('period_start')) merged.set('period_start', filters.periodStart)
    if (filters.regionId && !merged.has('region_id')) merged.set('region_id', filters.regionId)
    if (filters.productCategoryId && !merged.has('product_category_id')) {
      merged.set('product_category_id', filters.productCategoryId)
    }
    if (filters.projectId && !merged.has('project_id')) merged.set('project_id', filters.projectId)
    const qs = merged.toString()
    return qs ? `${path}?${qs}` : path
  }

  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-lg px-xl py-lg">
      <h1 className="text-2xl font-semibold tracking-tight">{t('title')}</h1>

      {loadError ? (
        <p className="text-sm text-destructive" role="alert">
          {t('loadFailed')} <span className="text-muted-foreground">{loadError}</span>
        </p>
      ) : (
        <SnapshotStateBanner
          state={bannerState}
          asOfText={computedAtText}
          recomputingText={bannerState === 'stale' ? t('staleNotice') : null}
          computingText={bannerState === 'computing' ? t('computingTitle') : null}
          errorText={
            bannerState === 'stale_error' && response?.compute_error
              ? t('computeError', { error: response.compute_error })
              : null
          }
          retryText={bannerState === 'stale_error' ? t('retry') : null}
          retryHref={bannerState === 'stale_error' ? `/${locale}/app` : null}
        />
      )}

      <ActiveFilters heading={tc('filters.heading')} items={activeFilters} />

      <ComparisonFilters
        companies={companies}
        categories={categories}
        values={filters}
        labels={{
          heading: tc('filters.heading'),
          competitors: tc('filters.competitors'),
          competitorsMax: tc('filters.competitorsMax', { max: MAX_COMPETITORS }),
          granularity: tc('filters.granularity'),
          month: tc('filters.month'),
          quarter: tc('filters.quarter'),
          year: tc('filters.year'),
          periodStart: tc('filters.periodStart'),
          apply: tc('filters.apply'),
          region: tc('filters.region'),
          allRegions: tc('filters.allRegions'),
          category: tc('filters.category'),
          allCategories: tc('filters.allCategories'),
          project: tc('filters.project'),
          noProject: tc('filters.noProject'),
          projectNarrows: tc('filters.projectNarrows'),
          selectAll: tc('filters.selectAll'),
          directoryPending: tc('filters.directoryPending')
        }}
      />

      {loadError ? null : isComputing ? (
        <div className="grid gap-md md:grid-cols-2 xl:grid-cols-4" aria-hidden="true">
          {Array.from({ length: 8 }, (_, i) => (
            <div key={i} className="h-32 animate-pulse rounded-lg border bg-card" />
          ))}
        </div>
      ) : hasFigures ? (
        <section aria-label={t('title')} className="grid gap-md md:grid-cols-2 xl:grid-cols-4">
          <KpiTile
            label={t('tiles.competitorsTracked')}
            value={
              figures?.competitors_tracked?.value == null
                ? null
                : formatNumber(locale, figures.competitors_tracked.value)
            }
            emptyText={t('empty.competitorsTracked')}
            href={withFilterSet(figures?.competitors_tracked?.link, comparisonHref)}
            openLabel={t('openTile')}
            period={periodText}
            asOf={computedAtText}
          />
          <KpiTile
            label={t('tiles.approvedRecordsAdded')}
            value={
              figures?.approved_records_added?.value == null
                ? null
                : formatNumber(locale, figures.approved_records_added.value)
            }
            emptyText={t('empty.approvedRecordsAdded')}
            href={withFilterSet(figures?.approved_records_added?.link, comparisonHref)}
            openLabel={t('openTile')}
            period={periodText}
            asOf={computedAtText}
          />
          <KpiTile
            label={t('tiles.ownPriceIndex')}
            value={
              figures?.own_price_index?.value == null
                ? null
                : formatNumber(locale, figures.own_price_index.value)
            }
            emptyText={t('empty.ownPriceIndex')}
            href={withFilterSet(figures?.own_price_index?.link, comparisonHref)}
            openLabel={t('openTile')}
            period={periodText}
            asOf={computedAtText}
          />
          <KpiTile
            label={t('tiles.featuresLeading')}
            value={
              figures?.features_leading?.value == null
                ? null
                : formatNumber(locale, figures.features_leading.value)
            }
            emptyText={t('empty.featuresLeading')}
            href={withFilterSet(figures?.features_leading?.link, comparisonHref)}
            openLabel={t('openTile')}
            period={periodText}
            asOf={computedAtText}
          />
          <KpiTile
            label={t('tiles.featuresLagging')}
            value={
              figures?.features_lagging?.value == null
                ? null
                : formatNumber(locale, figures.features_lagging.value)
            }
            emptyText={t('empty.featuresLagging')}
            href={withFilterSet(figures?.features_lagging?.link, comparisonHref)}
            openLabel={t('openTile')}
            period={periodText}
            asOf={computedAtText}
          />
          <KpiTile
            label={t('tiles.ownShareLargestSegment')}
            value={
              figures?.own_share_largest_segment?.value == null
                ? null
                : formatPercent(locale, figures.own_share_largest_segment.value)
            }
            emptyText={t('empty.ownShareLargestSegment')}
            href={withFilterSet(figures?.own_share_largest_segment?.link, comparisonHref)}
            openLabel={t('openTile')}
            period={periodText}
            asOf={computedAtText}
            note={
              figures?.own_share_largest_segment?.segment ??
              (figures?.own_share_largest_segment?.overall ? t('tiles.ownShareOverall') : null)
            }
          />
          <KpiTile
            label={t('tiles.ownVsCompetitorLocations')}
            value={(() => {
              const locations = figures?.own_vs_competitor_locations
              if (locations?.own == null || locations?.competitors == null) return null
              return t('locationsValue', {
                ownLabel: t('locationsOwn'),
                own: formatNumber(locale, locations.own),
                competitorsLabel: t('locationsCompetitors'),
                competitors: formatNumber(locale, locations.competitors)
              })
            })()}
            emptyText={t('empty.ownVsCompetitorLocations')}
            href={withFilterSet(figures?.own_vs_competitor_locations?.link, comparisonHref)}
            openLabel={t('openTile')}
            period={periodText}
            asOf={computedAtText}
          />
          {figures?.review_queue ? (
            <KpiTile
              label={t('tiles.reviewQueue')}
              value={null}
              emptyText={t('reviewQueueHint')}
              href={withFilterSet(figures.review_queue.href, figures.review_queue.href)}
              openLabel={t('reviewQueueCta')}
              tone="muted"
            />
          ) : null}
          {/* The API sends the freshness KPI with no link of its own (contract
              §5), and ui-contract §5 makes every tile activatable. It describes
              the figures on the comparison, so that is the view it opens, with
              the same filter set as every other tile. */}
          <KpiTile
            label={t('tiles.dataFreshness')}
            value={freshnessValue}
            emptyText={t('empty.dataFreshness')}
            note={freshnessNote}
            href={comparisonHref}
            openLabel={t('openTile')}
            period={periodText}
            asOf={computedAtText}
          />
        </section>
      ) : (
        <p className="text-sm text-muted-foreground">{t('noPriorFigure')}</p>
      )}
    </main>
  )
}
