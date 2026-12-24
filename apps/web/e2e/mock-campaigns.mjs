/**
 * Campaigns and offers for the mock API (spec 015 US2). Tenants and modes work
 * as in mock-records.mjs; in `supervisor-*` the caller is a Field Supervisor,
 * whom the API refuses here (D66).
 *
 * The days never change what they mean: one campaign ended, one has no known
 * end, one starts in 2099. A test that needs "today" adds its own.
 */

import { randomUUID } from 'node:crypto'

const BETA = '22222222-2222-2222-2222-222222222222'
const RIYADH = 'dddddddd-0000-4000-8000-000000000001'
const BEANS = 'aaaaaaaa-0000-4000-8000-000000000001'
const campaign = (n) => `cccccccc-0000-4000-8000-00000000000${n}`
const promotion = (n) => `eeeeeeee-0000-4000-8000-00000000000${n}`

function seed(empty) {
  if (empty) return { campaigns: [], promotions: [] }
  const campaigns = [
    [1, 'New year beans', 'Social media', '2026-01-20', '2026-02-10', 'approved'],
    [2, 'Winter mornings', 'Outdoor', '2026-11-10', null, 'approved'],
    [3, 'Founding day', 'In store', '2099-02-15', '2099-03-01', 'approved'],
    [4, 'Loyalty card', 'In store', '2026-12-01', null, 'submitted']
  ].map(([n, name, channel, starts_on, ends_on, review_state]) => ({
    id: campaign(n),
    company_id: BETA,
    name,
    channel,
    starts_on,
    ends_on,
    review_state,
    objective: null,
    description: null,
    spend_estimate: n === 1 ? '25000.0000' : null,
    currency: n === 1 ? 'SAR' : null
  }))
  const nothing = {
    company_id: BETA,
    campaign_id: null,
    product_id: null,
    region_id: null,
    location_id: null,
    value: null,
    value_kind: null,
    currency: null,
    review_state: 'approved'
  }
  const percent = { mechanic: 'discount', value: '20.0000', value_kind: 'percent' }
  const january = { starts_on: '2026-01-20', ends_on: '2026-02-10' }
  const promotions = [
    { title: 'Beans week', campaign_id: campaign(1), product_id: BEANS, ...percent, ...january },
    {
      title: 'Buy 2, get 1 free',
      mechanic: 'bundle',
      region_id: RIYADH,
      starts_on: '2026-10-05',
      ends_on: null
    }
  ].map((p, i) => ({ ...nothing, ...p, id: promotion(i + 1) }))
  return { campaigns, promotions }
}

const tenants = new Map()
function stateOf(tenant) {
  if (!tenants.has(tenant)) tenants.set(tenant, seed(tenant.startsWith('empty-')))
  return tenants.get(tenant)
}

/** `[status, body]`, `[status, slug]` for a refusal, or null when not ours. */
export function answerCampaigns(method, url, tenant, body) {
  const [, kind, id, tail] = url.pathname.split('/')
  const mode = tenant.split('-')[0]
  const state = stateOf(tenant)

  if (kind === 'reviews' && state[id]) {
    const record = state[id].find((r) => r.id === tail)
    if (!record) return [404, 'not_found']
    if (mode === 'unsent') return [500, 'internal_error']
    record.review_state = body.to_state
    return [200, record]
  }
  // What an offer names stays.
  if (kind === 'products' && method === 'DELETE') {
    return state.promotions.some((p) => p.product_id === id) ? [409, 'conflict'] : null
  }
  if (kind !== 'campaigns' && kind !== 'promotions') return null
  if (mode === 'supervisor') return [403, 'role_not_permitted']
  if (mode === 'broken') return [500, 'internal_error']
  const list = state[kind]
  if (!id && method === 'GET') {
    const company = url.searchParams.get('company_id')
    const items = list
      .filter((r) => !company || r.company_id === company)
      .filter((r) => mode !== 'viewer' || r.review_state === 'approved')
    return [200, { items, next_cursor: null, total: items.length }]
  }
  if (mode === 'viewer') return [403, 'forbidden']
  if (body.ends_on && body.ends_on < body.starts_on) return [422, 'date_range_invalid']
  if (!id) {
    const record = { ...body, id: randomUUID(), review_state: 'draft' }
    list.push(record)
    return [201, record]
  }
  const record = list.find((r) => r.id === id)
  if (!record) return [404, 'not_found']
  if (method === 'PATCH') {
    delete body.reason
    return [200, Object.assign(record, body, { review_state: 'draft' })]
  }
  if (method === 'DELETE') {
    if (state.promotions.some((p) => p.campaign_id === id)) return [409, 'conflict']
    list.splice(list.indexOf(record), 1)
    return [204, null]
  }
  return [200, record]
}
