/**
 * Region assignments for the mock API (spec 002 T018; contracts/http-api.md).
 *
 * The tenant id's first word sets who is asking, as in `mock-records.mjs`:
 *
 *   supervisor-*  a Field Supervisor with three regions, one of them view only
 *   unassigned-*  a Field Supervisor without a region
 *   dropped-*     a Field Supervisor whose regions do not load
 *   viewer-*      refused, as the API refuses that role
 *   uninvited-*, arabic-*, unloaded-*, delayed-*, limited-*, lost-*, outrun-*
 *                 an Owner, for the invitations page (mock-admin.mjs)
 *   anything else reads every row, as Owner, Admin and Analyst do
 *
 * The regions and assignments pages (spec 002 T074) ask for a tenant with one
 * of these middle words, `owner-tree-<uuid>`. Tenants with the same uuid share
 * one store, so an administrator and a supervisor see each other's changes:
 *
 *   *-tree-*    three small trees, one eight levels deep, and assignments
 *   *-bare-*    no region and no assignment
 *   *-broken-*  neither regions nor assignments load
 *   *-cut-*     as `tree`; each change is saved, and the connection drops
 */

import { randomUUID } from 'node:crypto'

import { memberRole } from './mock-admin.mjs'

const ROLES = {
  owner: 'owner',
  admin: 'admin',
  viewer: 'viewer',
  supervisor: 'field_supervisor',
  unassigned: 'field_supervisor',
  dropped: 'field_supervisor',
  uninvited: 'owner',
  arabic: 'owner',
  unloaded: 'owner',
  delayed: 'owner',
  limited: 'owner',
  lost: 'owner',
  outrun: 'owner'
}

const modeOf = (tenant) => tenant.split('-')[0]
/** Who `/me` says is signed in, by role: the first member of it (`mock-admin.mjs`). */
export const MEMBER_IDS = {
  owner: 'a0000000-0000-4000-8000-000000000001',
  admin: 'a0000000-0000-4000-8000-000000000003',
  analyst: 'a0000000-0000-4000-8000-000000000004',
  field_supervisor: 'cccccccc-0000-4000-8000-000000000001',
  viewer: 'a0000000-0000-4000-8000-000000000006'
}
export const roleOf = (tenant) => ROLES[modeOf(tenant)] ?? 'analyst'

const assignment = (n, region_name_en, region_name_ar, can_submit) => ({
  id: `dddddddd-0000-4000-8000-00000000000${n}`,
  user_id: 'cccccccc-0000-4000-8000-000000000001',
  scope_type: 'region',
  region_id: `eeeeeeee-0000-4000-8000-00000000000${n}`,
  region_name_en,
  region_name_ar,
  location_id: null,
  can_submit,
  assigned_by: null,
  created_at: '2026-12-01T09:00:00Z',
  revoked_at: null
})
// Sentinel names on purpose: real place names also occur in the app's own
// copy and timezone strings, which would make the refused-page check in
// my-area.spec.ts ("no region name in the HTML") fail on words that never
// came from an assignment.
const ASSIGNMENTS = [
  assignment(1, 'Sentinel North', 'منطقة سينتيل الشمالية', true),
  assignment(2, 'Sentinel West', 'منطقة سينتيل الغربية', false),
  assignment(3, 'Sentinel East', 'منطقة سينتيل الشرقية', true)
]

const UUID_AT_END = /([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})$/i

/** `owner-p2-race-<uuid>` -> `{ key: <uuid>, middles: ['p2', 'race'] }`. */
export function tenantParts(tenant) {
  const found = UUID_AT_END.exec(tenant)
  const head = found ? tenant.slice(0, found.index) : tenant
  const bits = head.split('-').filter(Boolean)
  return { key: found ? found[1] : tenant, middles: bits.slice(1) }
}

const SHAPES = ['tree', 'bare', 'broken', 'cut']
/** Smaller than the API's, so that the tree always comes in several pages. */
const PAGE = 4
const DEPTH = 8

export const SECOND_SUPERVISOR = 'cccccccc-0000-4000-8000-000000000002'
export const FREE_SUPERVISOR = 'cccccccc-0000-4000-8000-000000000003'
const FORMER = 'cccccccc-0000-4000-8000-000000000009'

export const regionId = (n) => `eeeeeeee-0000-4000-8000-0000000001${String(n).padStart(2, '0')}`
const region = (n, name_en, name_ar, parent = null) => ({
  id: regionId(n),
  name_en,
  name_ar,
  parent_region_id: parent === null ? null : regionId(parent),
  country: 'SA',
  created_at: '2026-11-01T09:00:00Z',
  updated_at: '2026-11-01T09:00:00Z'
})

const treeSeed = () => [
  region(1, 'Sentinel North', 'سينتيل الشمال'),
  region(2, 'Sentinel Middle', 'سينتيل الوسط', 1),
  region(3, 'Sentinel Alpha', 'سينتيل ألفا', 2),
  region(4, 'Sentinel West', 'سينتيل الغرب'),
  region(5, 'Sentinel Harbour', 'سينتيل الميناء', 4),
  ...Array.from({ length: DEPTH }, (_, n) =>
    region(11 + n, `Sentinel Level ${n + 1}`, `سينتيل المستوى ${n + 1}`, n ? 10 + n : null)
  )
]
const held = (n, user_id, region_n, can_submit, created, revoked = null) => ({
  id: `dddddddd-0000-4000-8000-0000000001${String(n).padStart(2, '0')}`,
  user_id,
  scope_type: 'region',
  region_id: regionId(region_n),
  location_id: null,
  can_submit,
  assigned_by: null,
  created_at: `${created}T09:00:00Z`,
  revoked_at: revoked && `${revoked}T09:00:00Z`
})
const heldSeed = () => [
  held(1, MEMBER_IDS.field_supervisor, 1, true, '2026-12-01'),
  held(2, MEMBER_IDS.field_supervisor, 4, false, '2026-12-02'),
  held(3, SECOND_SUPERVISOR, 4, true, '2026-12-03'),
  held(4, SECOND_SUPERVISOR, 1, false, '2026-10-02', '2026-10-30'),
  held(5, FORMER, 5, true, '2026-09-02', '2026-09-30')
]

const stores = new Map()
function storeOf(key, shape) {
  if (!stores.has(key)) {
    const full = shape !== 'bare'
    stores.set(key, { regions: full ? treeSeed() : [], held: full ? heldSeed() : [] })
  }
  return stores.get(key)
}

/** Whether a region of this tenant exists now. */
export function hasRegion(tenant, id) {
  const { key, middles } = tenantParts(tenant)
  const shape = SHAPES.find((name) => middles.includes(name))
  return Boolean(shape) && storeOf(key, shape).regions.some((r) => r.id === id)
}

function pageOf(items, get) {
  const start = get('cursor') ? items.findIndex((r) => r.id === get('cursor')) + 1 : 0
  const shown = items.slice(start, start + PAGE)
  return {
    items: shown,
    next_cursor: start + shown.length < items.length ? shown.at(-1).id : null
  }
}

/** The database's rules for the place of a region, or null when it may be there. */
function placeProblem(regions, id, parentId) {
  if (parentId === null) return null
  if (!regions.some((r) => r.id === parentId)) return 'cross_tenant_parent'
  const parentOf = (key) => regions.find((r) => r.id === key)?.parent_region_id ?? null
  let above = 0
  for (let at = parentId; at; at = parentOf(at)) {
    if (at === id) return 'cycle'
    above++
  }
  const height = (key) =>
    1 + Math.max(0, ...regions.filter((r) => r.parent_region_id === key).map((r) => height(r.id)))
  return above + (id ? height(id) : 1) > DEPTH ? 'depth_exceeded' : null
}

function answerTree(method, url, tenant, body, key, shape) {
  const [, kind, id] = url.pathname.split('/')
  if (kind !== 'regions' && kind !== 'assignments') return null
  const role = roleOf(tenant)
  const get = (name) => url.searchParams.get(name)
  const readers = [
    'owner',
    'admin',
    'analyst',
    ...(kind === 'assignments' ? ['field_supervisor'] : [])
  ]
  if (!readers.includes(role)) return [403, 'forbidden']
  if (shape === 'broken') return [500, 'internal_error']
  const store = storeOf(key, shape)
  const named = (row) => {
    const at = store.regions.find((r) => r.id === row.region_id)
    return { ...row, region_name_en: at?.name_en ?? null, region_name_ar: at?.name_ar ?? null }
  }

  if (method === 'GET' && kind === 'regions') {
    const byName = (a, b) => (a.name_en < b.name_en ? -1 : 1)
    return [200, pageOf([...store.regions].sort(byName), get)]
  }
  if (method === 'GET') {
    const rows = store.held.filter(
      (row) =>
        (get('include_revoked') === 'true' || !row.revoked_at) &&
        (role !== 'field_supervisor' || row.user_id === MEMBER_IDS.field_supervisor)
    )
    return [200, pageOf(rows.map(named), get)]
  }
  if (!['owner', 'admin'].includes(role)) return [403, 'forbidden']

  const saved = (status, content) => (shape === 'cut' ? [0] : [status, content])
  if (kind === 'assignments') {
    if (method === 'DELETE') {
      const row = store.held.find((r) => r.id === id)
      if (!row) return [404, 'not_found']
      row.revoked_at ??= new Date().toISOString()
      return saved(204, null)
    }
    if (body.scope_type === 'location') return [422, 'assignment_target_not_yet_supported']
    if (memberRole(tenant, body.user_id) !== 'field_supervisor')
      return [422, 'assignment_role_invalid']
    if (!store.regions.some((r) => r.id === body.region_id)) return [422, 'cross_tenant_reference']
    const same = (r) =>
      !r.revoked_at && r.user_id === body.user_id && r.region_id === body.region_id
    if (store.held.some(same)) return [409, 'conflict']
    const row = {
      ...held(0, body.user_id, 0, body.can_submit ?? true, '2026-12-28'),
      id: randomUUID(),
      region_id: body.region_id
    }
    store.held.push(row)
    return saved(201, named(row))
  }

  const row = id ? store.regions.find((r) => r.id === id) : null
  if (id && !row) return [404, 'not_found']
  if (method === 'DELETE') {
    const used =
      store.regions.some((r) => r.parent_region_id === id) ||
      store.held.some((r) => r.region_id === id)
    if (used) return [409, 'region_in_use']
    store.regions.splice(store.regions.indexOf(row), 1)
    return saved(204, null)
  }
  const next = { parent_region_id: null, ...row, ...body }
  const wrong = placeProblem(store.regions, id ?? null, next.parent_region_id)
  if (wrong) return [422, 'region_hierarchy_invalid', {}, { reason: wrong }]
  if (store.regions.some((r) => r.id !== id && r.name_en === next.name_en)) return [409, 'conflict']
  if (row) {
    Object.assign(row, next)
    return saved(200, row)
  }
  const added = { ...region(0, '', ''), ...next, id: randomUUID() }
  store.regions.push(added)
  return saved(201, added)
}

/** `[status, body]`, `[status, slug]` for a refusal, or null when not ours. */
export function answerRegions(method, url, tenant, body) {
  const { key, middles } = tenantParts(tenant)
  const shape = SHAPES.find((name) => middles.includes(name))
  if (shape) return answerTree(method, url, tenant, body, key, shape)
  if (method !== 'GET' || url.pathname !== '/assignments') return null
  const mode = modeOf(tenant)
  if (mode === 'dropped') return [500, 'internal_error']
  if (roleOf(tenant) === 'viewer') return [403, 'forbidden']
  return [200, { items: mode === 'unassigned' ? [] : ASSIGNMENTS, next_cursor: null }]
}
