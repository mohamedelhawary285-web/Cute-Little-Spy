import { cleanup, render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type {
  DashboardFigures,
  DashboardPeriod,
  ExecutiveDashboardResponse
} from '@/lib/analysis/dashboard'

import messages from '../../../../messages/en.json'
import DashboardPage from '../../../../app/[locale]/app/page'

/**
 * The executive dashboard screen (spec 010 T050, ui-contract §5).
 *
 * This renders the real page: the server-only modules it imports are replaced,
 * and nothing else is. Translations resolve against the real `messages/en.json`,
 * so an assertion on copy is an assertion on what a user reads.
 *
 * The API's half of this story is asserted over HTTP in
 * `apps/api/tests/integration/test_executive_dashboard.py` (T042); what is
 * asserted here is what the screen does with a body.
 */

const api = vi.hoisted(() => ({ responses: {} as Record<string, unknown> }))
const auth = vi.hoisted(() => ({ signedIn: true }))

vi.mock('next-intl/server', () => ({
  setRequestLocale: () => undefined,
  getTranslations: async ({ namespace }: { namespace: string }) => {
    const dictionary = (messages as Record<string, Record<string, unknown>>)[namespace]
    return (key: string, values?: Record<string, string | number>) => {
      const template = key
        .split('.')
        .reduce<unknown>(
          (node, part) => (node as Record<string, unknown> | undefined)?.[part],
          dictionary
        )
      return typeof template === 'string'
        ? template.replace(/\{(\w+)\}/g, (_match, name: string) => String(values?.[name] ?? ''))
        : key
    }
  }
}))

vi.mock('@/lib/auth/server', () => ({
  getServerApiContext: async () =>
    auth.signedIn
      ? { getAccessToken: async () => 'token', getTenantId: async () => 'tenant' }
      : null
}))

vi.mock('@/lib/api/client', () => ({
  createApiClient: () => ({
    call: (operationId: string) => Promise.resolve(api.responses[operationId])
  })
}))

vi.mock('@/i18n/navigation', () => ({
  Link: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
  usePathname: () => '/en/app',
  useRouter: () => ({ push: () => undefined, replace: () => undefined })
}))

const DASHBOARD = 'executive_dashboard_analysis_dashboard_executive_get'
const COMPARISON = 'comparison_analysis_comparison_get'
const COMPETITOR = '11111111-1111-4111-8111-111111111111'

const PERIOD: DashboardPeriod = {
  granularity: 'month',
  period_start: '2026-12-01',
  label: '2026-12'
}

const valueKpi = (value: number | null) => ({ value, period: PERIOD, link: '/app/comparison' })

function nineFigures(): DashboardFigures {
  return {
    competitors_tracked: valueKpi(4),
    approved_records_added: valueKpi(18),
    own_price_index: valueKpi(69.7),
    features_leading: valueKpi(0),
    features_lagging: valueKpi(0),
    own_share_largest_segment: {
      value: 25,
      segment: null,
      period: PERIOD,
      link: '/app/comparison'
    },
    own_vs_competitor_locations: {
      own: 2,
      competitors: 3,
      period: PERIOD,
      link: '/app/comparison'
    },
    review_queue: { count: null, href: '/app/reviews' },
    data_freshness: { oldest_computed_at: '2026-12-14T08:00:00.000Z', recomputing: false }
  }
}

function dashboard(
  overrides: Partial<ExecutiveDashboardResponse> = {},
  figures: DashboardFigures = nineFigures()
): ExecutiveDashboardResponse {
  return {
    state: 'fresh',
    computed_at: '2026-12-14T08:00:00.000Z',
    stale_since: null,
    filters: {},
    figures,
    record_counts: {},
    unconvertible_prices: 0,
    compute_error: null,
    ...overrides
  }
}

function comparisonResponse() {
  return {
    figures: {
      companies: [{ company_id: COMPETITOR, name: 'Competitor A', is_own: false, archived: false }]
    }
  }
}

async function openDashboard(search: Record<string, string> = {}) {
  const element = await DashboardPage({
    params: Promise.resolve({ locale: 'en' }),
    searchParams: Promise.resolve(search)
  } as unknown as Parameters<typeof DashboardPage>[0])
  return render(element)
}

/** The tile grid, named after the screen title. The filter statement above it
 * is also a labelled section, so a bare `section[aria-label]` finds both. */
const gridIn = (container: HTMLElement) => {
  void container
  return screen.getByRole('region', { name: 'Executive dashboard' })
}

const noGrid = () => screen.queryByRole('region', { name: 'Executive dashboard' })

/** Every tile the grid holds. A tile is a link when activatable, an article otherwise. */
const tilesIn = (grid: HTMLElement) =>
  Array.from(grid.querySelectorAll<HTMLElement>(':scope > a, :scope > article'))

const tileLabelled = (label: string) => screen.getByRole('link', { name: new RegExp(`^${label}`) })

describe('executive dashboard screen (ui-contract §5)', () => {
  beforeEach(() => {
    auth.signedIn = true
    api.responses = { [DASHBOARD]: dashboard(), [COMPARISON]: comparisonResponse() }
  })

  // Vitest runs without globals here, so Testing Library's automatic cleanup
  // is not registered and one test's screen would persist into the next.
  afterEach(cleanup)

  it('renders nine tiles for a role that may review, and tile 8 is a link with no number', async () => {
    const { container } = await openDashboard()

    expect(tilesIn(gridIn(container))).toHaveLength(9)
    const reviewQueue = tileLabelled('Review queue')
    expect(reviewQueue).toHaveAttribute('href', expect.stringContaining('/app/reviews'))
    // FR-016a: a way through, never a count of records awaiting review.
    expect(reviewQueue.textContent).not.toMatch(/\p{Nd}/u)
    expect(reviewQueue).toHaveTextContent('Open review queue')
  })

  it('reflows to eight tiles when tile 8 is absent, with no gap, placeholder or disabled tile', async () => {
    const eight = nineFigures()
    delete eight.review_queue
    api.responses[DASHBOARD] = dashboard({}, eight)

    const { container } = await openDashboard()
    const grid = gridIn(container)

    const tiles = tilesIn(grid)
    expect(tiles).toHaveLength(8)
    // Nothing at all is rendered for the ninth cell -- not an empty element.
    expect(grid.children).toHaveLength(8)
    expect(screen.queryByText('Review queue')).not.toBeInTheDocument()
    expect(screen.queryByText('Open review queue')).not.toBeInTheDocument()
    expect(grid.textContent).not.toMatch(/not available|unavailable|no access|placeholder/i)
    for (const tile of tiles) {
      expect(tile).not.toHaveAttribute('aria-disabled')
      expect(tile).not.toHaveAttribute('aria-hidden', 'true')
      expect(tile.querySelector('[disabled]')).toBeNull()
    }
  })

  it("gives every market tile its period and the dashboard's as-of time, and opens the comparison carrying the filter set", async () => {
    const { container } = await openDashboard({
      competitor_ids: COMPETITOR,
      granularity: 'month',
      period_start: '2026-12-01'
    })

    const marketTiles = tilesIn(gridIn(container)).filter(
      (tile) => !tile.textContent?.startsWith('Review queue')
    )
    expect(marketTiles).toHaveLength(8)
    for (const tile of marketTiles) {
      // FR-015: the period it covers, the time it was computed, and a way in.
      expect(tile).toHaveTextContent('Period: 2026-12')
      expect(tile).toHaveTextContent('As of')
      expect(tile.tagName).toBe('A')
      const href = tile.getAttribute('href') ?? ''
      expect(href).toContain('/app/comparison?')
      expect(href).toContain(`competitor_ids=${COMPETITOR}`)
      expect(href).toContain('granularity=month')
      expect(href).toContain('period_start=2026-12-01')
    }
  })

  it('renders a null value as the named empty state and never as zero', async () => {
    const figures = nineFigures()
    figures.own_price_index = valueKpi(null)
    api.responses[DASHBOARD] = dashboard({}, figures)

    await openDashboard()

    const tile = tileLabelled('Our price index vs market')
    // FR-013: the dimension that is empty, and the action that would fill it.
    expect(tile).toHaveTextContent(
      'No approved price in this period - approve a price list to see your index.'
    )
    expect(tile.querySelectorAll('.tabular-nums')).toHaveLength(0)
  })

  it('keeps every tile while stale and adds the recomputing notice', async () => {
    api.responses[DASHBOARD] = dashboard({
      state: 'stale',
      stale_since: '2026-12-14T09:00:00.000Z'
    })

    const { container } = await openDashboard()

    expect(tilesIn(gridIn(container))).toHaveLength(9)
    expect(tileLabelled('Our price index vs market')).toHaveTextContent('69.7')
    const banner = screen.getByRole('status')
    expect(banner).toHaveTextContent('As of')
    expect(banner).toHaveTextContent('Recomputing - the figures are the last computed values.')
  })

  it('shows skeletons and no tiles while computing', async () => {
    api.responses[DASHBOARD] = dashboard({ state: 'computing', computed_at: null, figures: null })

    const { container } = await openDashboard()

    expect(screen.getByText('Working this out for the first time.')).toBeInTheDocument()
    // The filter statement above the grid is also a labelled section, so this
    // names the grid rather than any `section[aria-label]`.
    expect(noGrid()).toBeNull()
    expect(container.querySelectorAll('[aria-hidden="true"] > div')).toHaveLength(8)
  })

  it('shows the signed-out state without asking the API for figures', async () => {
    auth.signedIn = false

    const { container } = await openDashboard()

    expect(screen.getByText('Sign in to see your dashboard.')).toBeInTheDocument()
    expect(container.querySelector('section[aria-label]')).toBeNull()
  })
})
