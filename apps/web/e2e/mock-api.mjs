import http from 'node:http'

const PORT = 4010

const dashboard = {
  state: 'fresh',
  computed_at: '2026-06-10T10:00:00Z',
  stale_since: null,
  filters: {},
  figures: {
    competitors_tracked: { value: 12, link: '/app/comparison' },
    approved_records_added: { value: 34, link: '/app/comparison' },
    own_price_index: { value: 98.4, link: '/app/comparison' },
    features_leading: { value: 5, link: '/app/comparison' },
    features_lagging: { value: 2, link: '/app/comparison' },
    own_share_largest_segment: { value: 0.27, segment: 'Premium', link: '/app/comparison' },
    own_vs_competitor_locations: { own: 8, competitors: 23, link: '/app/comparison' },
    review_queue: { href: '/app/review', count: null },
    data_freshness: { oldest_computed_at: '2026-06-10T09:45:00Z', recomputing: false }
  },
  record_counts: {},
  unconvertible_prices: 0,
  compute_error: null
}

const comparison = {
  state: 'fresh',
  computed_at: '2026-06-10T10:00:00Z',
  stale_since: null,
  filters: {},
  figures: {
    companies: [
      {
        company_id: '11111111-1111-1111-1111-111111111111',
        name: 'Acme',
        is_own: true,
        archived: false
      },
      {
        company_id: '22222222-2222-2222-2222-222222222222',
        name: 'Beta',
        is_own: false,
        archived: false
      }
    ],
    features: [
      {
        feature_id: 'f1',
        cells: {
          '11111111-1111-1111-1111-111111111111': true,
          '22222222-2222-2222-2222-222222222222': false
        },
        own_position: 'leads'
      }
    ],
    prices: {
      '11111111-1111-1111-1111-111111111111': {
        min: 10,
        avg: 12,
        max: 14,
        index: 98,
        currency: 'USD'
      },
      '22222222-2222-2222-2222-222222222222': {
        min: 11,
        avg: 13,
        max: 15,
        index: 102,
        currency: 'USD'
      }
    },
    presence: {
      '11111111-1111-1111-1111-111111111111': { locations: 8 },
      '22222222-2222-2222-2222-222222222222': { locations: 23 }
    }
  },
  record_counts: {},
  unconvertible_prices: 0,
  compute_error: null
}

function send(res, status, body) {
  const json = JSON.stringify(body)
  res.writeHead(status, {
    'content-type': 'application/json; charset=utf-8',
    'content-length': Buffer.byteLength(json),
    'access-control-allow-origin': '*',
    'access-control-allow-headers': 'authorization,content-type,x-tenant-id',
    'access-control-allow-methods': 'GET,POST,OPTIONS'
  })
  res.end(json)
}

const server = http.createServer((req, res) => {
  if (req.method === 'OPTIONS') {
    res.writeHead(204, {
      'access-control-allow-origin': '*',
      'access-control-allow-headers': 'authorization,content-type,x-tenant-id',
      'access-control-allow-methods': 'GET,POST,OPTIONS'
    })
    return res.end()
  }

  const url = new URL(req.url || '/', `http://127.0.0.1:${PORT}`)
  if (url.pathname === '/healthz') return send(res, 200, { ok: true })
  if (url.pathname === '/analysis/dashboard/executive') {
    // The freshness tile shows an AGE, computed by the server component with
    // `Date.now()` (app/[locale]/app/page.tsx formatAge). A fixed timestamp
    // therefore rendered a different, longer age every day ("187 days ago"),
    // which wrapped, grew the page and broke the visual baselines. Serve it
    // relative to the request instead, so the tile always reads "15 minutes
    // ago" -- the baseline -- while every other timestamp stays fixed.
    const oldest = new Date(Date.now() - 15 * 60 * 1000).toISOString()
    return send(res, 200, {
      ...dashboard,
      figures: {
        ...dashboard.figures,
        data_freshness: { ...dashboard.figures.data_freshness, oldest_computed_at: oldest }
      }
    })
  }
  if (url.pathname === '/analysis/comparison') return send(res, 200, comparison)

  return send(res, 404, {
    type: 'about:blank',
    title: 'Not Found',
    status: 404,
    detail: url.pathname
  })
})

server.listen(PORT, '127.0.0.1', () => {
  console.log(`mock api listening on http://127.0.0.1:${PORT}`)
})
