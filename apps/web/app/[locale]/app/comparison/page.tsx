import type { ComparisonResponse } from '@cute-little-spy/api-client'
import { getTranslations, setRequestLocale } from 'next-intl/server'

import { ActiveFilters } from '@/components/analysis/active-filters'
import {
  ComparisonFilters,
  type FilterCompanyOption,
  type FilterSelectOption,
  type FilterValues,
  type Granularity
} from '@/components/analysis/comparison-filters'
import {
  FeatureMatrix,
  type MatrixCompany,
  type MatrixFeature
} from '@/components/analysis/feature-matrix'
import { PresenceFigures, type PresenceRow } from '@/components/analysis/presence-figures'
import { PriceFigures, type PriceRow } from '@/components/analysis/price-figures'
import { PriceIndexChart, type IndexDatum } from '@/components/analysis/price-index-chart'
import { SnapshotStateBanner, type SnapshotBannerState } from '@/components/analysis/snapshot-state'
import { directionFor } from '@/i18n/direction'
import { MAX_COMPETITORS, periodStarts } from '@/lib/analysis/periods'
import { loadAllCategories } from '@/lib/analysis/categories'
import { ApiError } from '@/lib/api/errors'
import { getApi, getCompanies, getTenant } from '@/lib/records/server'
import type { Company } from '@/lib/records/types'
import { logCaught } from '@/lib/log'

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

function formatDateTime(locale: string, iso: string, timeZone: string): string {
  return new Intl.DateTimeFormat(locale, {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone
  }).format(new Date(iso))
}

export default async function ComparisonPage({
  params,
  searchParams
}: PageProps<'/[locale]/app/comparison'>) {
  const { locale } = await params
  const search: SearchInput = await searchParams
  setRequestLocale(locale)

  const t = await getTranslations({ locale, namespace: 'Comparison' })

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

  const api = await getApi()

  let response: ComparisonResponse | null = null
  let loadFailed = false
  // US9 sc.7: no competitor selected is a named empty state, not an error.
  // The API refuses the empty set (comparison_no_competitors), so the route
  // recognises that one answer instead of rendering it as a failure.
  let noCompetitors = false

  if (!api) {
    return (
      <main className="mx-auto flex max-w-6xl flex-col gap-lg px-xl py-lg">
        <h1 className="text-xl font-semibold">{t('title')}</h1>
        <p className="text-base text-muted-foreground">{t('signedOut')}</p>
        <p className="text-sm text-muted-foreground">{t('signedOutHint')}</p>
      </main>
    )
  }

  // spec 015 T019: the category control lists the tenant's used categories,
  // served live by GET /product-categories, every page of it. A failed fetch
  // leaves the list empty -- the control still renders with its "all
  // categories" option -- rather than failing the whole screen.
  const [categories, listed, tenant]: [FilterSelectOption[], Company[], { timezone: string }] =
    await Promise.all([loadAllCategories(api.client), getCompanies(), getTenant()])

  try {
    response = await api.client.call('comparison_analysis_comparison_get', {
      query: {
        competitor_ids: filters.competitorIds,
        granularity: filters.granularity,
        period_start: filters.periodStart,
        region_id: filters.regionId,
        product_category_id: filters.productCategoryId,
        project_id: filters.projectId
      }
    })
  } catch (cause) {
    logCaught('comparison', cause)
    if (cause instanceof ApiError && cause.slug === 'comparison_no_competitors') {
      noCompetitors = true
    } else {
      // Never the API's own words: they are not in the language of the page.
      loadFailed = true
    }
  }

  const companies: MatrixCompany[] = (response?.figures?.companies ?? []).map((company) => ({
    id: company.company_id,
    name: company.name,
    isOwn: company.is_own
  }))

  const features: MatrixFeature[] = (response?.figures?.features ?? []).map((feature) => ({
    id: feature.feature_id,
    cells: feature.cells,
    ownPosition: feature.own_position ?? null
  }))

  const priceFigures = response?.figures?.prices ?? {}
  const presenceFigures = response?.figures?.presence ?? {}

  const priceRows: PriceRow[] = companies.map((company) => {
    const price = priceFigures[company.id]
    return {
      id: company.id,
      name: company.name,
      isOwn: company.isOwn,
      min: price?.min ?? null,
      avg: price?.avg ?? null,
      max: price?.max ?? null,
      index: price?.index ?? null,
      currency: price?.currency ?? '',
      recordsText: price?.records != null ? t('prices.records', { count: price.records }) : null
    }
  })

  const presenceRows: PresenceRow[] = companies.map((company) => ({
    id: company.id,
    name: company.name,
    isOwn: company.isOwn,
    locations: presenceFigures[company.id]?.locations ?? null
  }))

  const indexData: IndexDatum[] = priceRows.map((row) => ({
    id: row.id,
    name: row.name,
    index: row.index,
    isOwn: row.isOwn
  }))

  // The choice is every company the team follows, not only the answer's: there is
  // no answer until one is chosen. An archived one that was chosen is not in the
  // list any more, and must still be there to take away.
  const filterOptions: FilterCompanyOption[] = [
    ...listed.map(({ id, name, isOwn }) => ({ id, name, isOwn, archived: false })),
    ...(response?.figures?.companies ?? [])
      .filter((company) => !listed.some((c) => c.id === company.company_id))
      .map((company) => ({
        id: company.company_id,
        name: company.name,
        isOwn: company.is_own,
        archived: company.archived ?? false
      }))
  ]

  const hasFigures = response !== null && response.figures !== null
  const isComputing = !loadFailed && response?.state === 'computing'

  const bannerState: SnapshotBannerState = loadFailed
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
      ? t('asOf', { time: formatDateTime(locale, response.computed_at, tenant.timezone) })
      : null
  const granularityLabels: Record<Granularity, string> = {
    month: t('filters.month'),
    quarter: t('filters.quarter'),
    year: t('filters.year')
  }
  const activeFilters = [
    {
      label: t('filters.competitors'),
      value: t('statement.competitors', { count: filters.competitorIds.length })
    },
    {
      label: t('filters.periodStart'),
      value: `${granularityLabels[filters.granularity]} / ${filters.periodStart}`
    },
    { label: t('filters.region'), value: filters.regionId ?? t('filters.allRegions') },
    {
      label: t('filters.category'),
      value: filters.productCategoryId ?? t('filters.allCategories')
    },
    { label: t('filters.project'), value: filters.projectId ?? t('filters.noProject') }
  ]

  const unconvertible = response?.unconvertible_prices ?? 0

  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-lg px-xl py-lg">
      <h1 className="text-xl font-semibold">{t('title')}</h1>

      {loadFailed ? (
        <p className="text-sm text-destructive" role="alert">
          {t('loadFailed')}
        </p>
      ) : noCompetitors ? null : (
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
          retryHref={bannerState === 'stale_error' ? `/${locale}/app/comparison` : null}
        />
      )}

      <ActiveFilters heading={t('filters.heading')} items={activeFilters} />

      <ComparisonFilters
        companies={filterOptions}
        categories={categories}
        values={filters}
        labels={{
          heading: t('filters.heading'),
          competitors: t('filters.competitors'),
          competitorsMax: t('filters.competitorsMax', { max: MAX_COMPETITORS }),
          granularity: t('filters.granularity'),
          month: t('filters.month'),
          quarter: t('filters.quarter'),
          year: t('filters.year'),
          periodStart: t('filters.periodStart'),
          apply: t('filters.apply'),
          region: t('filters.region'),
          allRegions: t('filters.allRegions'),
          category: t('filters.category'),
          allCategories: t('filters.allCategories'),
          project: t('filters.project'),
          noProject: t('filters.noProject'),
          projectNarrows: t('filters.projectNarrows'),
          selectAll: t('filters.selectAll'),
          directoryPending: t('filters.directoryPending')
        }}
      />

      {noCompetitors ? (
        <p className="text-sm text-muted-foreground">{t('selectCompetitors')}</p>
      ) : loadFailed ? null : isComputing ? (
        <div className="flex flex-col gap-md" aria-hidden="true">
          <div className="h-40 animate-pulse rounded-lg border bg-card" />
          <div className="h-64 animate-pulse rounded-lg border bg-card" />
          <div className="h-40 animate-pulse rounded-lg border bg-card" />
        </div>
      ) : hasFigures ? (
        <div className="flex flex-col gap-lg">
          <section aria-labelledby="matrix-heading" className="flex flex-col gap-sm">
            <h2 id="matrix-heading" className="text-lg font-semibold">
              {t('matrix.heading')}
            </h2>
            {features.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t('matrix.empty')}</p>
            ) : (
              <FeatureMatrix
                companies={companies}
                features={features}
                labels={{
                  feature: t('matrix.feature'),
                  ownCompany: t('matrix.ownCompany'),
                  holds: t('matrix.holds'),
                  doesNotHold: t('matrix.doesNotHold'),
                  notKnown: t('matrix.notKnown'),
                  leads: t('matrix.leads'),
                  lags: t('matrix.lags'),
                  level: t('matrix.level')
                }}
              />
            )}
          </section>

          <PriceFigures
            rows={priceRows}
            locale={locale}
            labels={{
              heading: t('prices.heading'),
              company: t('prices.company'),
              min: t('prices.min'),
              avg: t('prices.avg'),
              max: t('prices.max'),
              index: t('prices.index'),
              unconvertible:
                unconvertible > 0 ? t('prices.unconvertible', { count: unconvertible }) : null
            }}
          />

          <PriceIndexChart
            data={indexData}
            dir={directionFor(locale)}
            labels={{ heading: t('indexChart.heading'), axisLabel: t('indexChart.axisLabel') }}
          />

          <PresenceFigures
            rows={presenceRows}
            locale={locale}
            heading={t('presence.heading')}
            emptyText={t('presence.empty')}
          />
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">{t('noPriorFigure')}</p>
      )}
    </main>
  )
}
