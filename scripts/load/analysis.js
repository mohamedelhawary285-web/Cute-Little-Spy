/**
 * k6 load scenarios for spec 010 (T087): SC-001, SC-002, SC-003, SC-013, and
 * for spec 015 (T069): SC-001, the API calls of each of its pages.
 *
 * THREE processes, all needed: the database (reset + provision + the
 * staging-scale seed), the API, and the WORKER -- a cold request answers
 * `stale` by design and only the worker's warm pass publishes a snapshot. A
 * run without `worker.main.run` would measure stale re-reads:
 *
 *   pnpm run db:reset && pnpm run db:provision && pnpm run db:seed:scale
 *   LIVE_TENANT_SLUG=staging-scale \
 *   LIVE_USER_EMAIL=staging-owner@staging.example \
 *   LIVE_COMPETITORS='Staging Competitor 01,Staging Competitor 02,Staging Competitor 03,Staging Competitor 04,Staging Competitor 05,Staging Competitor 06,Staging Competitor 07,Staging Competitor 08,Staging Competitor 09,Staging Competitor 10,Staging Competitor 11,Staging Competitor 12,Staging Competitor 13,Staging Competitor 14,Staging Competitor 15,Staging Competitor 16,Staging Competitor 17,Staging Competitor 18,Staging Competitor 19,Staging Competitor 20' \
 *     uv run --package api python scripts/live_api_server.py
 *   uv run --package worker worker                              # its own terminal
 *   k6 run -e HANDOFF_PATH=<handoff.json> -e API_BASE_URL=http://127.0.0.1:8000 \
 *          scripts/load/analysis.js
 *
 * The token is the harness's own: `live_api_server.py` mints an RS256 token for
 * the seeded owner and installs its key through `set_jwks`, so no password, GoTrue
 * round trip or sign-in throttle sits in the measured path. (Real sign-in works
 * too since `db36e54` -- local GoTrue signs ES256 and the API accepts it; see
 * `pnpm e2e:prod` -- but it is not what this load run measures.) The 20 competitor
 * names are the staging seed's (`Staging Competitor NN`); `live_api_server.py`
 * splits LIVE_COMPETITORS on commas and strips each name, so the quoted list
 * matches the seed exactly. The cold scenario rotates through them.
 *
 * Every success criterion is a k6 threshold, so a miss exits non-zero:
 *   SC-001  dashboard p95 < 2 s
 *   SC-002  six-company comparison p95 < 2 s
 *   SC-003  95% of repeat reads of an unchanged filter set < 1 s
 *   SC-013  first-time filter set p95 < 5 s AND no request over 5 s, and every
 *           first answer carries figures -- `computing` FAILS this run. The
 *           bound's mechanics (a forced timeout, then a later read) are covered
 *           by apps/api/tests/integration/test_inline_compute_timeout.py.
 *   spec 015 SC-001  the calls of each page together, p95 < 2 s. They run after
 *           the scenarios above, so neither measures the other. The pages
 *           themselves are timed by apps/web/e2e-prod/pages.spec.ts.
 * plus `checks: rate==1` and `http_req_failed: rate==0`, so a fast 401, a
 * transport failure or a wrong state cannot pass.
 */

import http from 'k6/http'
import exec from 'k6/execution'
import { Trend } from 'k6/metrics'
import { check, fail, sleep } from 'k6'

const HANDOFF_PATH = __ENV.HANDOFF_PATH
if (!HANDOFF_PATH) {
  throw new Error('HANDOFF_PATH is required: the handoff.json written by live_api_server.py')
}

const handoff = JSON.parse(open(HANDOFF_PATH))
const API = __ENV.API_BASE_URL || handoff.api_base_url || 'http://127.0.0.1:8000'
const PERIOD = __ENV.PERIOD_START || '2026-12-01'
const headers = {
  Authorization: `Bearer ${handoff.token}`,
  'X-Tenant-Id': handoff.tenant_id,
  Accept: 'application/json'
}
const competitorIds = handoff.competitors.map((c) => c.id)
const fiveCompetitors = competitorIds.slice(0, 5)

const BINOMIAL = new Map()
function binomial(n, k) {
  if (k < 0 || k > n) return 0
  const key = `${n}:${k}`
  if (!BINOMIAL.has(key)) {
    let value = 1
    for (let i = 0; i < k; i++) value = (value * (n - i)) / (i + 1)
    BINOMIAL.set(key, Math.round(value))
  }
  return BINOMIAL.get(key)
}
const COMBINATIONS = binomial(competitorIds.length, 5)

/** Rank 1..C(pool,5)-1: never 0, which is the warmed five-competitor set. */
function coldRank(code) {
  return 1 + (code % (COMBINATIONS - 1))
}

/**
 * The 5-competitor subset of rank `code`, inside the populated period.
 *
 * Exact unranking of a 5-combination (combinatorial number system), so
 * distinct ranks give distinct sets. The period never changes, so the
 * aggregate still reads real Dec-2026 rows.
 */
function subsetOf(code) {
  const size = competitorIds.length
  const k = 5
  let rank = coldRank(code)
  const picked = []
  let start = 0
  for (let i = 0; i < k; i++) {
    for (let j = start; j < size; j++) {
      const block = binomial(size - j - 1, k - i - 1)
      if (rank < block) {
        picked.push(competitorIds[j])
        start = j + 1
        break
      }
      rank -= block
    }
  }
  return picked
}

function query(period, competitors) {
  const parts = competitors.map((id) => `competitor_ids=${id}`)
  parts.push('granularity=month', `period_start=${period}`)
  return parts.join('&')
}

function dashboardUrl(competitors) {
  return `${API}/analysis/dashboard/executive?${query(PERIOD, competitors)}`
}

function comparisonUrl(competitors) {
  return `${API}/analysis/comparison?${query(PERIOD, competitors)}`
}

function read(url) {
  return http.get(url, { headers })
}

// Every check guards `status`/`body` before parsing: a transport failure must
// be a FAILED CHECK, not an exception that aborts the iteration unrecorded.
function requireFresh(response, label) {
  check(response, {
    [`${label}: answers 200`]: (r) => r.status === 200,
    [`${label}: state is fresh`]: (r) =>
      r.status === 200 && r.body != null && r.json('state') === 'fresh',
    [`${label}: figures present`]: (r) =>
      r.status === 200 && r.body != null && r.json('figures') != null
  })
}

function requireColdState(response, label) {
  check(response, {
    [`${label}: answers 200`]: (r) => r.status === 200,
    // At the staging volume a first-time question must be COMPUTED, not merely
    // registered: `computing` is a fast born-stale answer too, so accepting it
    // would let a run with no figures at all pass SC-013. The forced-timeout
    // behaviour is covered by test_inline_compute_timeout.py, not here.
    [`${label}: figures present at scale volume`]: (r) => {
      if (r.status !== 200 || r.body == null) return false
      const state = r.json('state')
      return (state === 'stale' || state === 'fresh') && r.json('figures') != null
    }
  })
}

/**
 * What each page of spec 015 asks the API for: a list of steps, the requests of
 * one step at the same time, as in apps/web/src/lib/records/server.ts.
 */
const PAGES = {
  dashboard: () => [
    [
      `/market-summary?month=${PERIOD}`,
      `/analysis/comparison?${query(PERIOD, competitorIds.slice(0, 10))}`
    ]
  ],
  competitors: () => [[`/market-summary?month=${PERIOD}`, '/companies?limit=200']],
  price_changes: () => [[`/price-changes?month=${PERIOD}`]],
  products: ({ id }) => [
    [`/companies/${id}`],
    [`/product-prices?company_id=${id}`],
    ['/product-categories', `/store-images?company_id=${id}&limit=200`]
  ],
  product: ({ id, product }) => [
    [
      `/companies/${id}`,
      `/products/${product}`,
      `/products/${product}/price-history?limit=200`,
      `/store-images?product_id=${product}&limit=200`
    ],
    [`/campaigns?company_id=${id}&limit=200`, `/promotions?company_id=${id}&limit=200`]
  ],
  branches: ({ id, branch }) => [
    [`/companies/${id}`],
    [`/branches?company_id=${id}`],
    [`/store-images?location_id=${branch}&limit=200`],
    ['/regions?limit=200', `/locations?company_id=${id}&review_state=any&limit=200`]
  ],
  campaigns: ({ id }) => [
    [`/companies/${id}`],
    [`/campaigns?company_id=${id}&limit=200`, `/promotions?company_id=${id}&limit=200`],
    [
      `/products?company_id=${id}&limit=200`,
      `/locations?company_id=${id}&review_state=any&limit=200`,
      '/regions?limit=200'
    ]
  ]
}
const pageTime = new Trend('page_calls', true)

export const options = {
  // setup warms two filter sets (polling up to 50 s each, shared deadline) and
  // probes one cold question; k6's default 60 s is too tight for that.
  setupTimeout: '180s',
  scenarios: {
    // SC-001: the dashboard, warm filter set, sustained readers.
    dashboard: {
      executor: 'constant-vus',
      vus: 2,
      duration: '15s',
      exec: 'dashboard'
    },
    // SC-002: our company + five competitors.
    comparison: {
      executor: 'constant-vus',
      vus: 2,
      duration: '15s',
      exec: 'comparison'
    },
    // SC-003: repeat reads of ONE unchanged filter set (warmed in setup).
    repeat: {
      executor: 'constant-vus',
      vus: 2,
      duration: '15s',
      exec: 'repeat'
    },
    // SC-013: each iteration asks a question no one has asked.
    cold: {
      executor: 'per-vu-iterations',
      vus: 2,
      iterations: 8,
      exec: 'cold'
    },
    // Spec 015 SC-001: one reader going from page to page, then the next.
    pages: {
      executor: 'constant-vus',
      vus: 2,
      duration: '25s',
      startTime: '25s',
      exec: 'pages'
    }
  },
  thresholds: {
    // A failed check (401, 500, a stale figure where fresh is required)
    // fails the run even when every latency threshold passes.
    checks: ['rate==1'],
    http_req_failed: ['rate==0'],
    'http_req_duration{scenario:dashboard}': ['p(95)<2000'],
    'http_req_duration{scenario:comparison}': ['p(95)<2000'],
    'http_req_duration{scenario:repeat}': ['p(95)<1000'],
    'http_req_duration{scenario:cold}': ['p(95)<5000', 'max<5000'],
    ...Object.fromEntries(
      Object.keys(PAGES).map((page) => [`page_calls{page:${page}}`, ['p(95)<2000']])
    )
  }
}

export function setup() {
  // ONE offset for the whole run. `__VU`/`__ITER` cannot supply it: init code
  // runs once per VU, so each VU would get a different offset and their cold
  // ranges could overlap. Returned as setup data, read by every cold iteration.
  const offset = Number(__ENV.COLD_OFFSET || Date.now())

  // The 16 cold iterations of this run, logged once: distinct and never rank 0
  // (the warmed set) is what makes SC-013 a first-time measurement.
  const ranks = Array.from({ length: 16 }, (_, i) => coldRank(offset + 1 + i))
  console.log(`cold ranks: ${ranks.join(',')}`)
  if (new Set(ranks).size !== ranks.length || ranks.includes(0)) {
    fail(`cold ranks are not distinct and non-zero: ${ranks.join(',')}`)
  }

  // Warm both filter sets and require them PUBLISHED, not just answered: the
  // worker does the publishing, and without it this fails instead of timing
  // stale reads as if they were fresh ones. One shared deadline, well inside
  // setupTimeout.
  const deadline = Date.now() + 50_000
  for (const [label, url] of [
    ['dashboard', dashboardUrl(fiveCompetitors)],
    ['comparison', comparisonUrl(fiveCompetitors)]
  ]) {
    let last = 'no attempt'
    while (Date.now() < deadline) {
      const response = read(url)
      if (response.status !== 200) {
        fail(`${label}: ${response.status} ${response.body?.slice(0, 200)}`)
      }
      last = response.json('state')
      if (last === 'fresh') break
      sleep(1)
    }
    if (last !== 'fresh') {
      fail(`${label} never became fresh (last: ${last}); is the worker running?`)
    }
  }

  // And a cold question really is cold: a fresh answer would mean this rank was
  // already asked and SC-013 would be timing a cache hit.
  const probe = read(comparisonUrl(subsetOf(offset + 100)))
  if (probe.status === 200 && probe.body != null && probe.json('state') === 'fresh') {
    fail('the cold probe answered fresh: the rank is not first-time')
  }

  // One product and one branch of a company, for the pages that show one.
  const id = competitorIds[0]
  const first = (path) => {
    const response = read(`${API}${path}`)
    if (response.status !== 200) fail(`${path}: ${response.status}`)
    return response.json('items.0.id')
  }
  return {
    offset,
    subject: {
      id,
      product: first(`/products?company_id=${id}&limit=1`),
      branch: first(`/locations?company_id=${id}&limit=1`)
    }
  }
}

export function dashboard() {
  requireFresh(read(dashboardUrl(fiveCompetitors)), 'dashboard')
}

export function comparison() {
  requireFresh(read(comparisonUrl(fiveCompetitors)), 'comparison')
}

export function repeat() {
  requireFresh(read(comparisonUrl(fiveCompetitors)), 'repeat')
}

export function cold(data) {
  // `iterationInTest` is unique across the scenario's VUs; __VU is global to
  // the whole test (the cold VUs are not 1 and 2), so it cannot index these.
  const n = exec.scenario.iterationInTest
  const response = read(comparisonUrl(subsetOf(data.offset + 1 + n)))
  if (response.status === 200 && response.body != null) {
    const state = response.json('state')
    const figures = response.json('figures')
    const honest = (state === 'stale' || state === 'fresh') && figures != null
    if (!honest) {
      console.log(
        `cold n=${n} state=${state} figures=${figures == null ? figures : 'object'} ` +
          `body=${String(response.body).slice(0, 160)}`
      )
    }
  }
  requireColdState(response, 'cold')
}

export function pages(data) {
  for (const [page, steps] of Object.entries(PAGES)) {
    let time = 0
    for (const step of steps(data.subject)) {
      const answers = http.batch(step.map((path) => ['GET', `${API}${path}`, null, { headers }]))
      // The dashboard shows its figures without a price index that takes over a
      // second (INDEX_WAIT_MS in its page).
      time += Math.max(
        ...answers.map((r, i) =>
          step[i].startsWith('/analysis/comparison')
            ? Math.min(r.timings.duration, 1000)
            : r.timings.duration
        )
      )
      answers.forEach((r, i) =>
        check(r, {
          [`${page}: ${step[i].split('?')[0].replace(/[0-9a-f-]{36}/, '{id}')} answers 200`]: () =>
            r.status === 200
        })
      )
    }
    pageTime.add(time, { page })
    // Someone reads the page. Without a pause the run meets the API's own limit
    // of 600 requests a minute.
    sleep(0.5)
  }
}
