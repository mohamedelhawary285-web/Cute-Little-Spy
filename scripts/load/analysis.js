/**
 * k6 load scenarios for spec 010 (T087): SC-001, SC-002, SC-003, SC-013.
 *
 * Run against an API started by scripts/live_api_server.py -- local GoTrue
 * signs HS256 only and the API accepts RS256 only, so the harness's minted
 * token is the one credential that works:
 *
 *   pnpm run db:reset && pnpm run db:provision && pnpm run db:seed:scale
 *   uv run --package api python scripts/live_api_server.py   # env: staging tenant
 *   k6 run -e HANDOFF_PATH=<handoff.json> -e API_BASE_URL=http://127.0.0.1:8000 \\
 *          scripts/load/analysis.k6.js
 *
 * Every success criterion is a k6 threshold, so a miss exits non-zero:
 *   SC-001  dashboard p95 < 2 s
 *   SC-002  six-company comparison p95 < 2 s
 *   SC-003  95% of repeat reads of an unchanged filter set < 1 s
 *   SC-013  first-time filter set p95 < 5 s AND no request over 5 s
 *           (past the bound the API answers `state: computing`, never holds)
 *
 * `HANDOFF_PATH` is required and carries {token, tenant_id, competitors}.
 */

import http from 'k6/http'
import { check } from 'k6'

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

function query(period, competitors) {
  const parts = competitors.map((id) => `competitor_ids=${id}`)
  parts.push('granularity=month', `period_start=${period}`)
  return parts.join('&')
}

function dashboardUrl() {
  return `${API}/analysis/dashboard/executive?${query(PERIOD, fiveCompetitors)}`
}

function comparisonUrl(period) {
  return `${API}/analysis/comparison?${query(period, fiveCompetitors)}`
}

/** A month start, unique per iteration: a genuinely first-time question. */
function coldPeriod(n) {
  const d = new Date(Date.UTC(2015, n % 240, 1))
  return d.toISOString().slice(0, 10)
}

function read(url) {
  const response = http.get(url, { headers, tags: {} })
  check(response, {
    'answers 200': (r) => r.status === 200,
    'carries a state': (r) => typeof r.json('state') === 'string'
  })
  return response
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
    'http_req_duration{scenario:dashboard}': ['p(95)<2000'],
    'http_req_duration{scenario:comparison}': ['p(95)<2000'],
    'http_req_duration{scenario:repeat}': ['p(95)<1000'],
    'http_req_duration{scenario:cold}': ['p(95)<5000', 'max<5000']
  }
}

export function setup() {
  // Warm the repeat set so SC-003 measures repeat reads, not the first one.
  read(comparisonUrl(PERIOD))
  read(comparisonUrl(PERIOD))
}

export function dashboard() {
  read(dashboardUrl())
}

export function comparison() {
  read(comparisonUrl(PERIOD))
}

export function repeat() {
  read(comparisonUrl(PERIOD))
}

export function cold() {
  read(comparisonUrl(coldPeriod(__ITER + __VU * 100)))
}
