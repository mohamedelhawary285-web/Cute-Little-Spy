/**
 * k6 load scenarios for spec 010 (T087): SC-001, SC-002, SC-003, SC-013.
 *
 * THREE processes, all needed: the database (reset + provision + the
 * staging-scale seed), the API, and the WORKER -- a cold request answers
 * `stale` by design and only the worker's warm pass publishes a snapshot. A
 * run without `worker.main.run` would measure stale re-reads:
 *
 *   pnpm run db:reset && pnpm run db:provision && pnpm run db:seed:scale
 *   uv run --package api python scripts/live_api_server.py      # staging tenant
 *   uv run --package worker worker                              # its own terminal
 *   k6 run -e HANDOFF_PATH=<handoff.json> -e API_BASE_URL=http://127.0.0.1:8000 \
 *          scripts/load/analysis.js
 *
 * Local GoTrue signs HS256 only and the API accepts RS256 only, so the
 * harness's minted token is the one credential that works. Pass all 20
 * competitors in LIVE_COMPETITORS: the cold scenario rotates through them.
 *
 * Every success criterion is a k6 threshold, so a miss exits non-zero:
 *   SC-001  dashboard p95 < 2 s
 *   SC-002  six-company comparison p95 < 2 s
 *   SC-003  95% of repeat reads of an unchanged filter set < 1 s
 *   SC-013  first-time filter set p95 < 5 s AND no request over 5 s
 *           (past the bound the API answers `state: computing`, never holds)
 * plus `checks: rate==1`, so a fast 401 or a wrong state cannot pass.
 */

import http from 'k6/http'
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
// The cold rotations must not collide with the warmed set (rotation 0) nor
// with a previous run's cold sets, or the "first-time" question is a cache
// hit. A per-run offset, overridable for reproducibility, keeps them disjoint:
// warm = 0, cold = RUN+1..RUN+16, probe = RUN+100.
const RUN = Number(__ENV.COLD_OFFSET || Date.now())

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

/**
 * The 5-competitor subset of rank `code`, inside the populated period.
 *
 * This is the EXACT unranking of a 5-combination of the pool (combinatorial
 * number system), so distinct ranks give distinct sets -- a plain rotation had
 * only `pool.length` sets, and a mixed-radix walk collided within one run. The
 * per-run offset therefore lands on a set no earlier run used, up to
 * C(pool,5) ranks. The period never changes, so the aggregate still reads real
 * Dec-2026 rows.
 */
function subsetOf(code) {
  const size = competitorIds.length
  const k = 5
  let rank = code % binomial(size, k)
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

function read(url) {
  return http.get(url, { headers })
}

function requireFresh(response, label) {
  check(response, {
    [`${label}: answers 200`]: (r) => r.status === 200,
    [`${label}: state is fresh`]: (r) => r.json('state') === 'fresh',
    [`${label}: figures present`]: (r) => r.json('figures') != null
  })
}

function requireColdState(response, label) {
  check(response, {
    [`${label}: answers 200`]: (r) => r.status === 200,
    [`${label}: stale keeps figures, or computing has none`]: (r) => {
      const state = r.json('state')
      if (state === 'stale') return r.json('figures') != null
      if (state === 'computing') return r.json('figures') == null
      return false
    }
  })
}

export const options = {
  scenarios: {
    // SC-001: the dashboard, warm filter set, sustained readers.
    dashboard: { executor: 'constant-vus', vus: 2, duration: '15s', exec: 'dashboard' },
    // SC-002: our company + five competitors.
    comparison: { executor: 'constant-vus', vus: 2, duration: '15s', exec: 'comparison' },
    // SC-003: repeat reads of ONE unchanged filter set (warmed in setup).
    repeat: { executor: 'constant-vus', vus: 2, duration: '15s', exec: 'repeat' },
    // SC-013: each iteration asks a question no one has asked.
    cold: { executor: 'per-vu-iterations', vus: 2, iterations: 8, exec: 'cold' }
  },
  thresholds: {
    // A failed check (401, 500, a stale figure where fresh is required)
    // fails the run even when every latency threshold passes.
    checks: ['rate==1'],
    'http_req_duration{scenario:dashboard}': ['p(95)<2000'],
    'http_req_duration{scenario:comparison}': ['p(95)<2000'],
    'http_req_duration{scenario:repeat}': ['p(95)<1000'],
    'http_req_duration{scenario:cold}': ['p(95)<5000', 'max<5000']
  }
}

export function setup() {
  // Warm both filter sets and require them PUBLISHED, not just answered: the
  // worker does the publishing, and without it this fails instead of timing
  // stale reads as if they were fresh ones.
  for (const [label, url] of [
    ['dashboard', dashboardUrl(fiveCompetitors)],
    ['comparison', comparisonUrl(fiveCompetitors)]
  ]) {
    let last = 'no attempt'
    for (let attempt = 0; attempt < 60; attempt++) {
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

  // And a cold question really is cold: a fresh answer would mean this
  // rotation was already asked and SC-013 would be timing a cache hit.
  const cold = read(comparisonUrl(subsetOf(RUN + 100)))
  if (cold.json('state') === 'fresh') {
    fail('the cold probe answered fresh: the rotation is not first-time')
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

export function cold() {
  // Distinct per iteration: 2 VUs x 8 iterations = n 0..15.
  const n = (__VU - 1) * 8 + __ITER
  const response = read(comparisonUrl(subsetOf(RUN + 1 + n)))
  const state = response.json('state')
  const figures = response.json('figures')
  const honest =
    (state === 'stale' && figures != null) || (state === 'computing' && figures == null)
  if (!honest) {
    console.log(
      `cold n=${n} state=${state} figures=${figures == null ? figures : 'object'} ` +
        `body=${String(response.body).slice(0, 160)}`
    )
  }
  requireColdState(response, 'cold')
}
