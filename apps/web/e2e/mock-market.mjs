/**
 * The dashboard for the mock API (spec 015 US14). Beta's numbers are those of
 * the other fixtures, so what a figure opens has as many records as it says.
 *
 * The tenant id's first word sets the mode, as in mock-records.mjs. Here:
 *
 *   viewer-*     no `work`
 *   supervisor-* refused (D66)
 *   broken-*     500
 *   nobody-*     no competitor is followed
 *   unpriced-*   we have no approved price in the month
 *   alone-*      no competitor has one
 *   computing-*, stale-*, failed-*  the states of the price index
 *   slow-*       the comparison takes 4 s, the rest does not
 *   noindex-*    the comparison answers 500, the rest works
 *   garbled-*    the market summary answers 200 with nothing in it
 */

const OWN = '11111111-1111-1111-1111-111111111111'
const BETA = '22222222-2222-2222-2222-222222222222'
const GAMMA = '33333333-3333-3333-3333-333333333333'
const DELTA = '44444444-4444-4444-4444-444444444444'
const EPSILON = '55555555-5555-5555-5555-555555555555'
const id = (kind, n) => `${kind.repeat(8)}-0000-4000-8000-00000000000${n}`

const step = (n, company_id, company, product_id, product, was, now, change_pct, day) => ({
  id: id('f', n),
  company_id,
  company,
  product_id,
  product,
  amount: now,
  previous_amount: was,
  currency: 'SAR',
  change: (now - was).toFixed(2),
  change_pct,
  effective_from: day
})
const DECEMBER = [
  step(
    1,
    DELTA,
    'Delta',
    id('a', 7),
    'Filter coffee 1 kg',
    '80.00',
    '72.00',
    '-10.0',
    '2026-12-18'
  ),
  step(2, GAMMA, 'Gamma', id('a', 6), 'Espresso capsules', '30.00', '31.50', '5.0', '2026-12-09')
]
const OCTOBER = [
  step(3, BETA, 'Beta', id('a', 1), 'Arabica beans 250 g', '39.00', '44.00', '12.8', '2026-10-01')
]
const changesIn = (month) =>
  [...DECEMBER, ...OCTOBER].filter((c) => c.effective_from.slice(0, 7) === month.slice(0, 7))

const latest = (c) => ({
  product_id: c.product_id,
  product: c.product,
  change: c.change,
  change_pct: c.change_pct,
  currency: c.currency,
  on: c.effective_from
})
const company = (cid, name, products, branches, running_campaigns, change) => ({
  id: cid,
  name,
  products,
  branches,
  running_campaigns,
  latest_price_change: change ? latest(change) : null
})
const news = (kind, cid, name, n, on, text_data) => ({
  kind,
  company_id: cid,
  company: name,
  id: id('f', n),
  on,
  text_data
})
const priceNews = (c, n) =>
  news('price', c.company_id, c.company, n, c.effective_from, {
    name: c.product,
    product_id: c.product_id,
    direction: c.change > 0 ? 'up' : 'down',
    amount: c.amount,
    currency: c.currency
  })

function summary(month, mode) {
  const none = mode === 'nobody'
  const changes = none ? [] : changesIn(month)
  const up = changes.filter((c) => c.change > 0).length
  const companies = [
    company(BETA, 'Beta', 5, 4, 1, OCTOBER[0]),
    company(DELTA, 'Delta', 3, 12, 0, DECEMBER[0]),
    company(EPSILON, 'Epsilon', 0, 3, 0, null),
    company(GAMMA, 'Gamma', 2, 5, 2, DECEMBER[1])
  ]
  const nothing = {
    awaiting_products: 0,
    awaiting_branches: 0,
    awaiting_campaigns: 0,
    branches_without_location: 0,
    products_without_price: 0
  }
  return {
    as_of: '2026-12-24T07:40:00Z',
    month,
    price_changes: { up, down: changes.length - up, records: changes.length },
    competitor_branches: none
      ? { records: 0, own: 2, unplaced: 0 }
      : { records: 24, own: 2, unplaced: 1 },
    running_campaigns: none ? { records: 0, upcoming: 0 } : { records: 3, upcoming: 1 },
    companies: none ? [] : companies,
    latest_changes: none
      ? []
      : [
          news('picture', BETA, 'Beta', 5, '2026-12-20', {
            name: 'Olaya',
            location_id: id('b', 1)
          }),
          priceNews(DECEMBER[0], 1),
          news('branch', GAMMA, 'Gamma', 6, '2026-12-15', { name: 'Al Yasmin' }),
          priceNews(DECEMBER[1], 2),
          news('campaign', BETA, 'Beta', 7, '2026-11-10', { name: 'Winter mornings' })
        ],
    ...(mode === 'viewer'
      ? {}
      : {
          work: none
            ? {
                awaiting_review: 0,
                branches_without_location: 0,
                products_without_price: 0,
                awaiting_companies: 0,
                awaiting_elsewhere: 0,
                companies: []
              }
            : {
                awaiting_review: 6,
                branches_without_location: 1,
                products_without_price: 3,
                awaiting_companies: 1,
                awaiting_elsewhere: 2,
                companies: [
                  {
                    id: BETA,
                    name: 'Beta',
                    ...nothing,
                    awaiting_branches: 1,
                    awaiting_campaigns: 1,
                    branches_without_location: 1,
                    products_without_price: 1
                  },
                  {
                    id: OWN,
                    name: 'Acme',
                    ...nothing,
                    awaiting_products: 1,
                    products_without_price: 2
                  }
                ]
              }
        })
  }
}

/** `[status, body]`, `[status, slug]` for a refusal, or null when not ours. */
export function answerMarket(method, url, tenant) {
  const list = url.pathname === '/price-changes'
  if (method !== 'GET' || (!list && url.pathname !== '/market-summary')) return null
  const mode = tenant.split('-')[0]
  if (mode === 'supervisor') return [403, 'role_not_permitted']
  if (mode === 'broken') return [500, 'internal_error']
  if (mode === 'garbled' && url.pathname === '/market-summary') return [200, {}]
  const month = url.searchParams.get('month')
  if (!list) return [200, summary(month, mode)]
  const items = changesIn(month)
  return [200, { items, next_cursor: null, total: items.length }]
}

/** The comparison as this tenant's dashboard gets it; null when it fails. */
export function comparisonFor(tenant, answer) {
  const mode = tenant.split('-')[0]
  const { prices } = answer.figures
  if (mode === 'noindex') return null
  if (mode === 'computing')
    return { ...answer, state: 'computing', figures: null, computed_at: null }
  if (mode === 'stale') answer.state = 'stale'
  if (mode === 'failed') {
    answer.state = 'stale'
    answer.compute_error = 'TimeoutError: aggregate exceeded its budget'
  }
  for (const cid of Object.keys(prices)) {
    if (mode === 'unpriced' ? cid === OWN : mode === 'alone' && cid !== OWN) delete prices[cid]
  }
  return answer
}
