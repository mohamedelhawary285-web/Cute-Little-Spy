import http from 'node:http'

import { answerBranches, servePublic } from './mock-branches.mjs'
import { answerCampaigns } from './mock-campaigns.mjs'
import { answerRecords } from './mock-records.mjs'

const PORT = 4010

/**
 * Deterministic API stand-in for the analysis Playwright suites.
 *
 * The fixture is FIVE companies -- our own plus four competitors -- so US9
 * scenario 1 can select three and prove the fourth never appears. Requests
 * are answered by filtering that catalogue to the requested `competitor_ids`.
 *
 * Response MODES are carried by `project_id`, the one filter the screens
 * forward verbatim and that has no directory control yet (the project
 * selector renders only after spec 009 serves a list). Each mode id below is
 * a well-formed uuid, so the screens treat it as an ordinary filter:
 *
 *   1 viewer       dashboard omits the review-queue tile (FR-016a)
 *   2 forbidden    the tenant's standard 403 problem (US10 sc.4)
 *   3 stale        figures kept, stale marker on (US12 sc.2)
 *   4 stale_error  figures kept, failure notice + error (FR-028)
 *   5 computing    no prior figure: figures null, skeletons
 *   6 empty        the price index KPI has no approved data
 *   7 no_competitors  /analysis/comparison answers 422 (US9 sc.7)
 */

const MODE_PREFIX = '00000000-0000-4000-8000-0000000000'
const MODES = {
  [`${MODE_PREFIX}01`]: 'viewer',
  [`${MODE_PREFIX}02`]: 'forbidden',
  [`${MODE_PREFIX}03`]: 'stale',
  [`${MODE_PREFIX}04`]: 'stale_error',
  [`${MODE_PREFIX}05`]: 'computing',
  [`${MODE_PREFIX}06`]: 'empty',
  [`${MODE_PREFIX}07`]: 'no_competitors'
}

const OWN = '11111111-1111-1111-1111-111111111111'
const BETA = '22222222-2222-2222-2222-222222222222'
const GAMMA = '33333333-3333-3333-3333-333333333333'
const DELTA = '44444444-4444-4444-4444-444444444444'
const EPSILON = '55555555-5555-5555-5555-555555555555'

const companies = [
  { company_id: OWN, name: 'Acme', is_own: true, archived: false },
  { company_id: BETA, name: 'Beta', is_own: false, archived: false },
  { company_id: GAMMA, name: 'Gamma', is_own: false, archived: false },
  { company_id: DELTA, name: 'Delta', is_own: false, archived: false },
  { company_id: EPSILON, name: 'Epsilon', is_own: false, archived: false }
]

const features = [
  {
    feature_id: 'GPS',
    cells: {
      [OWN]: 'holds',
      [BETA]: 'holds',
      [GAMMA]: 'does_not_hold',
      [DELTA]: 'not_known',
      [EPSILON]: 'holds'
    },
    own_position: 'leads'
  },
  {
    feature_id: 'Camera',
    cells: {
      [OWN]: 'does_not_hold',
      [BETA]: 'holds',
      [GAMMA]: 'holds',
      [DELTA]: 'holds',
      [EPSILON]: 'not_known'
    },
    own_position: 'lags'
  },
  {
    feature_id: 'Battery',
    cells: {
      [OWN]: 'holds',
      [BETA]: 'not_known',
      [GAMMA]: 'does_not_hold',
      [DELTA]: 'holds',
      [EPSILON]: 'does_not_hold'
    },
    own_position: 'level'
  }
]

const priceSeed = {
  [OWN]: { min: 10, avg: 12, max: 14, index: 96, currency: 'SAR', records: 2 },
  [BETA]: { min: 13, avg: 15, max: 17, index: 120, currency: 'SAR', records: 1 },
  [GAMMA]: { min: 8, avg: 9, max: 10, index: 72, currency: 'SAR', records: 1 },
  [DELTA]: { min: 10, avg: 11, max: 12, index: 88, currency: 'SAR', records: 1 },
  [EPSILON]: { min: 12, avg: 13, max: 14, index: 104, currency: 'SAR', records: 1 }
}

const presenceSeed = { [OWN]: 8, [BETA]: 23, [GAMMA]: 5, [DELTA]: 12, [EPSILON]: 3 }
const shareSeed = { [OWN]: 0.27, [BETA]: 0.22, [GAMMA]: 0.18, [DELTA]: 0.19, [EPSILON]: 0.14 }

function modeOf(url) {
  return MODES[url.searchParams.get('project_id') || ''] ?? 'default'
}

function requested(url) {
  const ids = url.searchParams.getAll('competitor_ids')
  return ids.length ? companies.filter((c) => c.is_own || ids.includes(c.company_id)) : companies
}

function comparisonBody(url, mode) {
  const shown = requested(url)
  const ids = new Set(shown.map((c) => c.company_id))
  return {
    state: mode === 'stale' || mode === 'stale_error' ? 'stale' : 'fresh',
    computed_at: '2026-06-10T10:00:00Z',
    stale_since: mode === 'stale' || mode === 'stale_error' ? '2026-06-10T10:05:00Z' : null,
    filters: filtersOf(url),
    figures: {
      companies: shown,
      features: features.map((f) => ({
        ...f,
        cells: Object.fromEntries(Object.entries(f.cells).filter(([id]) => ids.has(id)))
      })),
      prices: Object.fromEntries([...ids].map((id) => [id, priceSeed[id]])),
      market_share: Object.fromEntries(
        [...ids].map((id) => [
          id,
          { approved: shareSeed[id] !== undefined, share_pct: shareSeed[id] * 100 }
        ])
      ),
      presence: Object.fromEntries([...ids].map((id) => [id, { locations: presenceSeed[id] }]))
    },
    record_counts: {
      companies: shown.length,
      features: features.length,
      prices: [...ids].reduce((n, id) => n + priceSeed[id].records, 0),
      market_share: ids.size,
      presence: [...ids].reduce((n, id) => n + presenceSeed[id], 0)
    },
    unconvertible_prices: 0,
    compute_error: mode === 'stale_error' ? 'TimeoutError: aggregate exceeded its budget' : null
  }
}

function filtersOf(url) {
  return {
    competitor_ids: url.searchParams.getAll('competitor_ids'),
    granularity: url.searchParams.get('granularity') || 'month',
    period_start: url.searchParams.get('period_start') || '2026-12-01',
    region_id: url.searchParams.get('region_id'),
    product_category_id: url.searchParams.get('product_category_id'),
    project_id: url.searchParams.get('project_id')
  }
}

function dashboardBody(url, mode) {
  const figures = {
    competitors_tracked: { value: 4, link: '/app/comparison' },
    approved_records_added: { value: 34, link: '/app/comparison' },
    own_price_index: {
      value: mode === 'empty' ? null : 96,
      link: '/app/comparison'
    },
    features_leading: { value: 2, link: '/app/comparison' },
    features_lagging: { value: 1, link: '/app/comparison' },
    own_share_largest_segment: {
      value: 0.27,
      segment: 'Premium',
      overall: false,
      link: '/app/comparison'
    },
    own_vs_competitor_locations: { own: 8, competitors: 43, link: '/app/comparison' },
    review_queue: { href: '/app/review', count: null },
    data_freshness: {
      oldest_computed_at: new Date(Date.now() - 15 * 60 * 1000).toISOString(),
      recomputing: mode === 'stale'
    }
  }
  if (mode === 'viewer') delete figures.review_queue
  const period = {
    granularity: filtersOf(url).granularity,
    period_start: filtersOf(url).period_start,
    label: filtersOf(url).period_start.slice(0, 7)
  }
  for (const kpi of Object.values(figures)) if ('value' in kpi) kpi.period = period
  return {
    state:
      mode === 'computing'
        ? 'computing'
        : mode === 'stale' || mode === 'stale_error'
          ? 'stale'
          : 'fresh',
    computed_at: mode === 'computing' ? null : '2026-06-10T10:00:00Z',
    stale_since: mode === 'stale' || mode === 'stale_error' ? '2026-06-10T10:05:00Z' : null,
    filters: filtersOf(url),
    figures: mode === 'computing' ? null : figures,
    record_counts: {},
    unconvertible_prices: 0,
    compute_error: mode === 'stale_error' ? 'TimeoutError: aggregate exceeded its budget' : null
  }
}

function problem(res, status, slug, title) {
  return send(res, status, { type: `/problems/${slug}`, title, status })
}

function send(res, status, body) {
  if (status === 204) return res.writeHead(204).end()
  const json = JSON.stringify(body)
  res.writeHead(status, {
    'content-type': status >= 400 ? 'application/problem+json' : 'application/json; charset=utf-8',
    'content-length': Buffer.byteLength(json),
    'access-control-allow-origin': '*',
    'access-control-allow-headers': 'authorization,content-type,x-tenant-id',
    'access-control-allow-methods': 'GET,POST,PATCH,DELETE,OPTIONS'
  })
  res.end(json)
}

const server = http.createServer(async (req, res) => {
  if (req.method === 'OPTIONS') {
    res.writeHead(204, {
      'access-control-allow-origin': '*',
      'access-control-allow-headers': 'authorization,content-type,x-tenant-id',
      'access-control-allow-methods': 'GET,POST,PATCH,DELETE,OPTIONS'
    })
    return res.end()
  }

  const url = new URL(req.url || '/', `http://127.0.0.1:${PORT}`)
  const mode = modeOf(url)
  if (url.pathname === '/healthz') return send(res, 200, { ok: true })
  if (servePublic(req, res, url)) return

  if (mode === 'forbidden') {
    return problem(res, 403, 'role_not_permitted', 'Your role cannot open this screen.')
  }

  if (url.pathname === '/analysis/dashboard/executive') {
    return send(res, 200, dashboardBody(url, mode))
  }

  if (url.pathname === '/analysis/comparison') {
    if (mode === 'no_competitors' && url.searchParams.getAll('competitor_ids').length === 0) {
      return problem(
        res,
        422,
        'comparison_no_competitors',
        'Select at least one competitor to compare.'
      )
    }
    return send(res, 200, comparisonBody(url, mode))
  }

  // spec 015: the category control's live options.
  if (url.pathname === '/product-categories') {
    return send(res, 200, {
      items: [
        { id: '0c5f0a4e-0000-4000-8000-000000000001', name: 'Premium' },
        { id: '0c5f0a4e-0000-4000-8000-000000000002', name: 'Snacks' }
      ],
      next_cursor: null
    })
  }

  // spec 015 US12: companies, products and prices.
  const chunks = []
  for await (const chunk of req) chunks.push(chunk)
  const raw = Buffer.concat(chunks)
  const type = String(req.headers['content-type'] ?? '')
  const tenant = String(req.headers['x-tenant-id'] ?? '')
  const body = type.startsWith('multipart/')
    ? await new Response(raw, { headers: { 'content-type': type } }).formData()
    : raw.length
      ? JSON.parse(raw)
      : {}
  const answer =
    answerCampaigns(req.method, url, tenant, body) ??
    (await answerBranches(req.method, url, tenant, body)) ??
    answerRecords(req.method, url, tenant, body)
  if (answer) {
    const [status, content] = answer
    return status >= 400 ? problem(res, status, content, content) : send(res, status, content)
  }

  return problem(res, 404, 'not_found', `No mock for ${url.pathname}`)
})

server.listen(PORT, '127.0.0.1', () => {
  console.log(`mock api listening on http://127.0.0.1:${PORT}`)
})
