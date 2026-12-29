/**
 * Companies, products and prices for the mock API (spec 015 US12).
 *
 * Unlike the analysis fixtures these can be written to. Every tenant id gets
 * its own copy of the seed on first use, so a test that saves something picks
 * a new tenant id and cannot disturb another test. The id's first word sets
 * the mode:
 *
 *   viewer-*     /me answers Viewer; approved records only
 *   supervisor-* /me answers Field Supervisor; no campaigns (mock-campaigns.mjs)
 *   unassigned-*, dropped-*  Field Supervisor too (mock-regions.mjs)
 *   owner-*, admin-*  /me answers that role
 *   empty-*      no products
 *   broken-*     the product list answers 500
 *   forbidden-*  the product list answers 403
 *   unsent-*     saving works, sending for review does not
 *   anything else is an Analyst
 */

import { randomUUID } from 'node:crypto'

import { MEMBER_IDS, roleOf } from './mock-regions.mjs'

const OWN = '11111111-1111-1111-1111-111111111111'
const BETA = '22222222-2222-2222-2222-222222222222'
const COMPANIES = [
  [OWN, 'Acme', 'own'],
  [BETA, 'Beta', 'competitor'],
  ['33333333-3333-3333-3333-333333333333', 'Gamma', 'competitor'],
  ['44444444-4444-4444-4444-444444444444', 'Delta', 'competitor'],
  ['55555555-5555-5555-5555-555555555555', 'Epsilon', 'competitor']
].map(([id, name, kind]) => ({ id, name, kind, archived_at: null, review_state: 'approved' }))

const COFFEE = ['0c5f0a4e-0000-4000-8000-000000000001', 'Premium']
const SNACKS = ['0c5f0a4e-0000-4000-8000-000000000002', 'Snacks']
const product = (n) => `aaaaaaaa-0000-4000-8000-00000000000${n}`

function seed(empty, tenant) {
  const products = [
    [1, 'Arabica beans 250 g', COFFEE],
    [2, 'Cold brew 330 ml', COFFEE],
    [3, 'Date cookies', SNACKS],
    [4, 'Drip bags', COFFEE],
    [5, 'Travel mug', null]
  ].map(([n, name, category]) => ({
    id: product(n),
    company_id: BETA,
    name,
    sku: `B-${n}`,
    category_id: category?.[0] ?? null,
    category: category?.[1] ?? null,
    review_state: 'approved'
  }))
  const prices = [
    [1, '39.00', 'SAR', '2026-03-01', 'store_visit', 'Olaya branch'],
    [1, '44.00', 'SAR', '2026-10-01', 'website', 'https://beta.example/beans'],
    [2, '14.00', 'SAR', '2026-04-10', 'store_visit', null],
    [2, '12.50', 'SAR', '2026-09-15', 'flyer', null],
    [3, '18.00', 'SAR', '2026-08-20', null, null],
    [5, '20.00', 'USD', '2026-02-01', 'website', null],
    [5, '69.00', 'SAR', '2026-07-01', 'store_visit', null]
  ].map(([n, amount, currency, effective_from, source_kind, source_locator]) => ({
    id: randomUUID(),
    product_id: product(n),
    amount,
    currency,
    effective_from,
    source_kind,
    source_locator,
    review_state: 'approved'
  }))
  const companies = COMPANIES.filter((c) => c.kind === 'own' || !tenant.startsWith('nobody-'))
  return empty ? { companies, products: [], prices: [] } : { companies, products, prices }
}

const tenants = new Map()
function stateOf(tenant) {
  if (!tenants.has(tenant)) tenants.set(tenant, seed(tenant.startsWith('empty-'), tenant))
  return tenants.get(tenant)
}

/** The approved prices of one product, oldest first, each with its change. */
function steps(state, productId) {
  const today = new Date().toISOString().slice(0, 10)
  const rows = state.prices
    .filter((p) => p.product_id === productId && p.review_state === 'approved')
    .sort((a, b) => a.effective_from.localeCompare(b.effective_from))
  const current = rows.filter((p) => p.effective_from <= today).at(-1)
  return rows.map((p, i) => {
    const before = rows[i - 1]
    const change = before?.currency === p.currency ? p.amount - before.amount : null
    return {
      ...p,
      previous: before ? { amount: before.amount, currency: before.currency } : null,
      change: change?.toFixed(2) ?? null,
      change_pct: change === null ? null : ((change * 100) / before.amount).toFixed(1),
      is_current: p === current,
      upcoming: p.effective_from > today
    }
  })
}

function row(state, item, editor) {
  const now = steps(state, item.id).find((p) => p.is_current)
  return {
    product: item,
    current: now ?? null,
    previous: now?.previous ?? null,
    change: now?.change ?? null,
    change_pct: now?.change_pct ?? null,
    awaiting_review:
      editor && state.prices.some((p) => p.product_id === item.id && p.review_state === 'submitted')
  }
}

const page = (items) => ({ items, next_cursor: null, total: items.length })
const NOT_FOUND = [404, 'not_found']

/** `[status, body]`, `[status, slug]` for a refusal, or null when not ours. */
/**
 * `<role>-teams-<uuid>`: a person in three teams, whichever of them is open.
 * With `teams2` they have left the second one by the next time `/me` is read.
 */
function teamsOf(tenant) {
  const [, kind, ...rest] = tenant.split('-')
  if (kind !== 'teams' && kind !== 'teams2') return null
  const team = (role, tenant_name, tenant_status = 'active') => ({
    tenant_id: `${role}-${kind}-${rest.join('-')}`,
    tenant_name,
    tenant_slug: role,
    tenant_status,
    role
  })
  const all = [
    team('owner', 'Dune Coffee'),
    team('viewer', 'Palm Bakery'),
    team('admin', 'Cedar Market', 'suspended')
  ]
  if (kind === 'teams') return all
  meReads.set(tenant, (meReads.get(tenant) ?? 0) + 1)
  return meReads.get(tenant) > 1 ? [all[0], all[2]] : all
}
const meReads = new Map()

export function answerRecords(method, url, tenant, body) {
  const path = url.pathname
  const mode = tenant.split('-')[0]
  const editor = mode !== 'viewer'
  const role = roleOf(tenant)
  const state = stateOf(tenant)
  const get = (name) => url.searchParams.get(name)

  if (path === '/me') {
    const membership = {
      tenant_id: tenant,
      tenant_name: 'Dune Coffee',
      tenant_slug: 'dune',
      tenant_status: 'active',
      role
    }
    const teams = teamsOf(tenant)
    return [
      200,
      {
        // One person, whichever of their teams is open.
        user_id: MEMBER_IDS[teams ? 'owner' : role],
        full_name: 'Sara Al-Otaibi',
        memberships: teams ?? [membership]
      }
    ]
  }
  if (path === '/tenant') return [200, { base_currency: 'SAR', timezone: 'Asia/Riyadh' }]
  if (path === '/companies' && method === 'GET') {
    return [200, page(state.companies.filter((c) => editor || c.review_state === 'approved'))]
  }
  if (path === '/companies') {
    if (!editor) return [403, 'forbidden']
    const added = { ...body, id: randomUUID(), archived_at: null, review_state: 'draft' }
    state.companies.push(added)
    return [201, added]
  }
  if (path.startsWith('/companies/')) {
    const found = state.companies.find((c) => path === `/companies/${c.id}`)
    return found ? [200, found] : NOT_FOUND
  }

  if (path === '/product-prices') {
    if (mode === 'broken') return [500, 'internal_error']
    if (mode === 'forbidden') return [403, 'forbidden']
    const q = (get('q') ?? '').toLowerCase()
    const change = get('change')
    const kept = state.products
      .filter((p) => p.company_id === get('company_id'))
      .filter((p) => editor || p.review_state === 'approved')
      .filter((p) => `${p.name} ${p.sku}`.toLowerCase().includes(q))
      .filter((p) => !get('category_id') || p.category_id === get('category_id'))
      .map((p) => row(state, p, editor))
      .filter(({ change: c }) => {
        const moved = c > 0 ? 'up' : c < 0 ? 'down' : 'none'
        return !change || change === moved
      })
    return [200, page(kept)]
  }

  const [, kind, id, tail] = path.split('/')
  if (kind === 'reviews') {
    const record = state[id]?.find((r) => r.id === tail)
    if (!record) return NOT_FOUND
    if (mode === 'unsent') return [500, 'internal_error']
    record.review_state = body.to_state
    return [200, record]
  }
  if (kind !== 'products' && kind !== 'prices') return null
  if (method !== 'GET' && !editor) return [403, 'forbidden']
  const list = state[kind]

  if (!id && method === 'POST') {
    if (kind === 'products' && list.some((p) => p.sku === body.sku)) return [409, 'duplicate_sku']
    const record = { category_id: null, ...body, id: randomUUID(), review_state: 'draft' }
    list.push(record)
    return [201, record]
  }
  if (!id) {
    return [200, page(list.filter((p) => !get('product_id') || p.product_id === get('product_id')))]
  }

  const record = list.find((r) => r.id === id)
  if (!record) return NOT_FOUND
  if (tail === 'price-history') return [200, page(steps(state, id).reverse())]
  if (method === 'PATCH') {
    delete body.reason
    return [200, Object.assign(record, body, { review_state: 'draft' })]
  }
  if (method === 'DELETE') {
    list.splice(list.indexOf(record), 1)
    return [204, null]
  }
  return [200, record]
}
