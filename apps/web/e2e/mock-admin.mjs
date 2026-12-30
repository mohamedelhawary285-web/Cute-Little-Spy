/**
 * Invitations for the mock API (spec 002 T040; contracts/http-api.md
 * "Invitations").
 *
 * Every tenant id gets its own copy of the seed on first use, as in
 * `mock-records.mjs`. The id's first word sets who is asking and what goes
 * wrong; the words below all answer as Owner in `/me` (`mock-regions.mjs`):
 *
 *   owner-*, admin-*  read and change; an Admin has no say over Owner rows
 *   uninvited-*       nobody was invited yet
 *   arabic-*          the tenant's default language is Arabic
 *   unloaded-*        the list answers 500
 *   delayed-*         every answer about invitations takes three seconds
 *   limited-*         50 emails were sent: the next one in 24 minutes
 *   lost-*            a new invitation is saved, and the connection drops
 *   outrun-*          somebody accepts the invitation just before each change
 *   anything else     refused, as the API refuses the other roles
 *
 * Every address ends in `@invited.example`: a page that must not show any is
 * checked for that.
 *
 * Members (spec 002 T068; `/members`, `/me` below) share the tenant's last
 * segment (its uuid) as their store key, so several personas of one tenant
 * can be signed in at once, as in real life. A persona tenant names the
 * member it acts as between the role word and the uuid: `viewer-p1-<uuid>`
 * is the first member seeded as a Viewer; without a persona segment the
 * first member of the tenant word's role acts (`owner-*`, `admin-*`,
 * `analyst-*` by default, `supervisor-*`, `viewer-*`). Middle words pick
 * the seed's shape:
 *
 *   *-last-*           one Owner only: removal and demotion are refused
 *   *-race-*           two Owners (personas p1 and p2 remove themselves)
 *   *-nofield-*        no Field Supervisor
 *   *-stale-*           the first change a caller makes is beaten to it:
 *                      the mock changes the member first, then answers 409
 *
 * Member names and addresses are sentinels (`@sentinel-members.example`):
 * no real name or place string from app copy may be used to prove a leak.
 * The Field Supervisor's id is the `/assignments` seed's user; their
 * `assignment_count` is 2 (2 current, 1 revoked) per C1 of T067, and is
 * the number the role-change dialog must state.
 */

import { randomUUID } from 'node:crypto'

import { answerAudit } from './mock-audit.mjs'
import {
  FREE_SUPERVISOR,
  hasRegion,
  MEMBER_IDS,
  SECOND_SUPERVISOR,
  regionId,
  roleOf,
  tenantParts
} from './mock-regions.mjs'

const DAY = 86_400_000
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
const ROLES = ['owner', 'admin', 'analyst', 'viewer', 'field_supervisor']
const FIELDS = ['email', 'role', 'locale', 'pending_assignments']
/** Already a member of the tenant, so an invitation is refused. */
const MEMBER = 'member@invited.example'
/** Smaller than the API's, so that the seed has a second page whatever is asked. */
const PAGE = 20
const RETRY_AFTER = 24 * 60

const invitation = (email, role, status, day, more = {}) => {
  const created = Date.parse(`${day}T08:00:00Z`)
  return {
    id: randomUUID(),
    email: `${email}@invited.example`,
    role,
    pending_assignments: [],
    status,
    invited_by: '99999999-0000-4000-8000-000000000001',
    invited_by_name: 'Noura Al-Harbi',
    created_at: new Date(created).toISOString(),
    expires_at: new Date(created + 7 * DAY).toISOString(),
    accepted_at: status === 'accepted' ? new Date(created + DAY).toISOString() : null,
    revoked_at: status === 'revoked' ? new Date(created + DAY).toISOString() : null,
    superseded_by: null,
    locale: 'en',
    email_status: 'sent',
    skipped_regions: 0,
    email_erased: false,
    ...more
  }
}

/** With regions in the tenant (T078): some planned, and one skipped on joining. */
const plannedSeed = () => [
  invitation('planned', 'field_supervisor', 'pending', '2026-12-27', {
    pending_assignments: [1, 3].map((n) => ({
      scope_type: 'region',
      region_id: regionId(n),
      can_submit: true
    }))
  }),
  invitation('skipped', 'field_supervisor', 'accepted', '2026-12-26', { skipped_regions: 1 })
]

/** Newest first, as the API lists them. */
function seed() {
  const replacement = invitation('khalid', 'field_supervisor', 'accepted', '2026-12-15')
  return [
    invitation('boss', 'owner', 'pending', '2026-12-26'),
    invitation('omar', 'viewer', 'pending', '2026-12-25'),
    invitation('huda', 'analyst', 'pending', '2026-12-24', { email_status: 'failed' }),
    replacement,
    invitation('khalid', 'field_supervisor', 'superseded', '2026-12-14', {
      superseded_by: replacement.id
    }),
    invitation('fahad', 'analyst', 'expired', '2026-12-12', { invited_by_name: 'Sami Al-Qahtani' }),
    invitation('maha', 'viewer', 'revoked', '2026-12-08', {
      invited_by: null,
      invited_by_name: null
    }),
    invitation('erased-placeholder', 'viewer', 'expired', '2026-09-10', { email_erased: true }),
    ...Array.from({ length: 30 }, (_, n) =>
      invitation(`guest${n + 1}`, 'viewer', 'accepted', '2026-08-01')
    )
  ]
}

const tenants = new Map()
function rowsOf(tenant) {
  if (!tenants.has(tenant)) {
    const planned = tenantParts(tenant).middles.includes('tree') ? plannedSeed() : []
    tenants.set(tenant, tenant.startsWith('uninvited-') ? [] : [...planned, ...seed()])
  }
  return tenants.get(tenant)
}

function issue(rows, { email, role, locale, pending_assignments = [] }) {
  const now = Date.now()
  const added = {
    ...invitation('', role, 'pending', new Date(now).toISOString().slice(0, 10)),
    email,
    locale,
    pending_assignments,
    invited_by_name: 'Sara Al-Otaibi',
    created_at: new Date(now).toISOString(),
    expires_at: new Date(now + 7 * DAY).toISOString(),
    email_status: 'sending'
  }
  rows.unshift(added)
  return added
}

// ---------------------------------------------------------------------------
// Members (spec 002 T068). The real shapes are spec 001's `Member` plus the
// `email` of T071; refusals reuse the API's slugs (`problems.py`).
// ---------------------------------------------------------------------------

const member = (user_id, full_name, email, role, joined, assignment_count = 0) => ({
  user_id,
  full_name,
  email: `${email}@sentinel-members.example`,
  role,
  created_at: `${joined}T08:00:00Z`,
  // C1 (T067): current assignments, always present, 0 outside the Field
  // Supervisor role. The seeded supervisor has exactly 2 current and 1
  // revoked (`_revokedAssignments`, never exposed), whatever count a page
  // might derive from `/assignments`.
  assignment_count,
  _revokedAssignments: assignment_count === 2 ? 1 : 0,
  // The role this persona was seeded with; a persona tenant keeps naming
  // that member after a change (or a removal) alters the live role.
  _seedRole: role
})

/** Two more Field Supervisors, for the assignments page (T074): one with nothing. */
const moreSupervisors = () => [
  member(SECOND_SUPERVISOR, 'Sentinel Second', 'fieldtwo', 'field_supervisor', '2026-04-02', 1),
  member(FREE_SUPERVISOR, 'Sentinel Free', 'fieldfree', 'field_supervisor', '2026-04-03')
]

function memberSeed(middles) {
  const owner = member(MEMBER_IDS.owner, 'Sentinel Owner', 'owner', 'owner', '2026-01-05')
  const second = member(
    'a0000000-0000-4000-8000-000000000002',
    'Sentinel Secondowner',
    'secondowner',
    'owner',
    '2026-01-06'
  )
  return [
    ...(middles.includes('race') ? [owner, second] : [owner]),
    member(MEMBER_IDS.admin, 'Sentinel Admin', 'admin', 'admin', '2026-02-01'),
    member(MEMBER_IDS.analyst, 'Sentinel Analyst', 'analyst', 'analyst', '2026-03-01'),
    member(
      MEMBER_IDS.field_supervisor,
      'Sentinel Field',
      'field',
      'field_supervisor',
      '2026-04-01',
      2
    ),
    ...(middles.includes('tree') || middles.includes('cut') ? moreSupervisors() : []),
    member(MEMBER_IDS.viewer, 'Sentinel Viewer', 'viewer', 'viewer', '2026-05-01'),
    // Joined before names were asked for (spec 002 edge case): no name, so
    // the page must show the address instead.
    member('a0000000-0000-4000-8000-000000000007', null, 'nameless', 'analyst', '2026-06-01')
  ]
}

const memberStores = new Map()

function memberStore(tenant) {
  const { key, middles } = tenantParts(tenant)
  if (!memberStores.has(key)) {
    const seeded = memberSeed(middles)
    if (middles.includes('nofield'))
      seeded.splice(0, seeded.length, ...seeded.filter((m) => m.role !== 'field_supervisor'))
    memberStores.set(key, {
      byId: new Map(seeded.map((m) => [m.user_id, m])),
      order: seeded.map((m) => m.user_id),
      live: new Set(seeded.map((m) => m.user_id)),
      actors: new Map(),
      staleArmed: middles.includes('stale')
    })
  }
  return memberStores.get(key)
}

/** The role a member of this tenant has now, or null for nobody. */
export function memberRole(tenant, userId) {
  const store = memberStore(tenant)
  return store.live.has(userId) ? store.byId.get(userId).role : null
}

/** The member this tenant string acts as, stable across changes/removal. */
function actorOf(store, tenant) {
  if (store.actors.has(tenant)) return store.byId.get(store.actors.get(tenant))
  const { middles } = tenantParts(tenant)
  const persona = middles.map((w) => /^p(\d+)$/.exec(w)?.[1]).find(Boolean)
  const seeded = store.order
    .map((id) => store.byId.get(id))
    .filter((m) => m._seedRole === roleOf(tenant))
  const actor = seeded[Number(persona ?? 1) - 1] ?? seeded[0]
  if (actor) store.actors.set(tenant, actor.user_id)
  return actor
}

const publicMember = ({ user_id, full_name, email, role, created_at, assignment_count }) => ({
  user_id,
  full_name,
  email,
  role,
  created_at,
  assignment_count: assignment_count ?? 0
})

/** What a rival did first, in the stale mode: a role the caller did not ask for. */
const beatenToIt = (role) =>
  ({
    viewer: 'field_supervisor',
    analyst: 'viewer',
    field_supervisor: 'analyst',
    admin: 'analyst',
    owner: 'admin'
  })[role] ?? 'analyst'

/**
 * Members answers, or null when the path is not ours. Runs before the
 * invitations branch; `/me` is intercepted only for a persona tenant or a
 * tenant whose members were already touched, so every other suite keeps
 * the `/me` of `mock-records.mjs`.
 */
function answerMembers(method, url, tenant, body) {
  const { key, middles } = tenantParts(tenant)
  const persona = middles.some((w) => /^p\d+$/.test(w))
  // In several teams: `teamsOf` in mock-records.mjs answers `/me`.
  const several = middles.some((w) => /^teams2?$/.test(w))

  if (
    url.pathname === '/me' &&
    method === 'GET' &&
    !several &&
    (persona || memberStores.has(key))
  ) {
    const store = memberStore(tenant)
    const actor = actorOf(store, tenant)
    if (!actor) return null
    if (!store.live.has(actor.user_id))
      return [200, { user_id: actor.user_id, full_name: actor.full_name, memberships: [] }]
    return [
      200,
      {
        user_id: actor.user_id,
        full_name: actor.full_name,
        memberships: [
          {
            tenant_id: tenant,
            tenant_name: 'Dune Coffee',
            tenant_slug: 'dune',
            tenant_status: 'active',
            role: actor.role
          }
        ]
      }
    ]
  }

  const [, kind, id] = url.pathname.split('/')
  if (kind !== 'members') return null

  const store = memberStore(tenant)
  const actor = actorOf(store, tenant)
  const actorRole = actor && store.live.has(actor.user_id) ? actor.role : null
  const readers = ['owner', 'admin', 'analyst']

  if (!id && method === 'GET') {
    if (!readers.includes(actorRole)) return [403, 'forbidden']
    return [
      200,
      {
        items: store.order
          .filter((uid) => store.live.has(uid))
          .map((uid) => publicMember(store.byId.get(uid))),
        next_cursor: null
      }
    ]
  }

  if (id === 'transfer-ownership') {
    if (method !== 'POST') return null
    if (actorRole !== 'owner') return [403, 'forbidden']
    if (body.to_user_id === actor.user_id) return [422, 'validation_failed']
    if (!store.live.has(body.to_user_id)) return [404, 'not_found']
    const next = store.byId.get(body.to_user_id)
    Object.assign(next, { role: 'owner', assignment_count: 0 })
    actor.role = 'admin'
    return [204, null]
  }

  if (!['owner', 'admin'].includes(actorRole)) return [403, 'forbidden']
  const target = store.live.has(id) ? store.byId.get(id) : null
  if (!target) return [404, 'not_found']
  if (target.role === 'owner' && actorRole !== 'owner') return [403, 'forbidden']
  const owners = () => [...store.live].filter((uid) => store.byId.get(uid).role === 'owner').length
  // A rival changed this member first (the stale mode). As in the API, only a
  // caller who says which role they saw is told; anyone else would overwrite it.
  const outrun = (seen) => {
    if (store.staleArmed) {
      store.staleArmed = false
      target.role = beatenToIt(target.role)
      if (target.role !== 'field_supervisor') target.assignment_count = 0
    }
    return Boolean(seen) && seen !== target.role
  }

  if (method === 'PATCH') {
    if (!ROLES.includes(body.role)) return [422, 'validation_failed']
    if (body.role === 'owner' && actorRole !== 'owner') return [403, 'forbidden']
    if (target.role === 'owner' && body.role !== 'owner' && owners() === 1)
      return [409, 'last_owner_protected']
    if (outrun(body.expected_role)) return [409, 'conflict']
    if (target.role === 'field_supervisor' && body.role !== 'field_supervisor')
      target.assignment_count = 0 // leaving the role withdraws the assignments
    target.role = body.role
    return [200, publicMember(target)]
  }
  if (method === 'DELETE') {
    if (target.role === 'owner' && owners() === 1) return [409, 'last_owner_protected']
    if (outrun(url.searchParams.get('expected_role'))) return [409, 'conflict']
    store.live.delete(target.user_id)
    return [204, null]
  }
  return null
}

function list(rows, get) {
  const kept = rows.filter((r) => !get('status') || r.status === get('status'))
  const start = get('cursor') ? kept.findIndex((r) => r.id === get('cursor')) + 1 : 0
  const items = kept.slice(start, start + Math.min(Number(get('limit') ?? PAGE), PAGE))
  return { items, next_cursor: start + items.length < kept.length ? items.at(-1).id : null }
}

/**
 * `[status, body]`, `[status, slug, headers]` for a refusal, or null when not
 * ours. Status 0 closes the connection without an answer.
 */
export async function answerAdmin(method, url, tenant, body) {
  const mode = tenant.split('-')[0]
  const role = roleOf(tenant)
  const manager = role === 'owner' || role === 'admin'
  const defaultLocale = mode === 'arabic' ? 'ar' : 'en'
  if (method === 'GET' && url.pathname === '/tenant' && manager) {
    const settings = { name: 'Dune Coffee', default_locale: defaultLocale, role }
    return [200, { ...settings, base_currency: 'SAR', timezone: 'Asia/Riyadh' }]
  }

  const audit = await answerAudit(method, url, manager, tenant)
  if (audit) return audit

  const members = answerMembers(method, url, tenant, body)
  if (members) return members

  const [, kind, id, tail] = url.pathname.split('/')
  if (kind !== 'invitations') return null
  if (!manager) return [403, 'forbidden']
  if (mode === 'delayed') await new Promise((done) => setTimeout(done, 3000))
  const rows = rowsOf(tenant)

  if (!id && method === 'GET') {
    if (mode === 'unloaded') return [500, 'internal_error']
    return [200, list(rows, (name) => url.searchParams.get(name))]
  }

  const limited = [429, 'rate_limited', { 'retry-after': String(RETRY_AFTER) }]
  if (!id && method === 'POST') {
    const email = String(body.email ?? '')
      .trim()
      .toLowerCase()
    const known = Object.keys(body).every((name) => FIELDS.includes(name))
    const locale = body.locale ?? defaultLocale
    if (!known || !EMAIL.test(email) || !ROLES.includes(body.role))
      return [422, 'validation_failed']
    if (!['en', 'ar'].includes(locale)) return [422, 'validation_failed']
    if (body.role === 'owner' && role !== 'owner') return [403, 'forbidden']
    const planned = body.pending_assignments ?? []
    if (planned.length && body.role !== 'field_supervisor') return [422, 'planned_regions_invalid']
    if (!planned.every((p) => hasRegion(tenant, p.region_id)))
      return [422, 'planned_regions_invalid']
    if (mode === 'limited') return limited
    if (email === MEMBER) return [409, 'already_member']
    if (rows.some((r) => r.email === email && r.status === 'pending')) {
      return [409, 'invitation_exists']
    }
    const added = issue(rows, { ...body, email, locale })
    return mode === 'lost' ? [0] : [201, added]
  }

  const row = rows.find((r) => r.id === id)
  if (!row) return [404, 'not_found']
  if (row.role === 'owner' && role !== 'owner') return [403, 'forbidden']
  if (mode === 'outrun') Object.assign(row, { status: 'accepted', accepted_at: row.expires_at })
  if (method === 'DELETE' && !tail) {
    if (row.status !== 'pending') return [409, 'conflict']
    Object.assign(row, { status: 'revoked', revoked_at: new Date().toISOString() })
    return [204, null]
  }
  if (method === 'POST' && tail === 'resend') {
    if (!['pending', 'expired'].includes(row.status)) return [409, 'conflict']
    if (mode === 'limited') return limited
    // The API leaves out the regions that were deleted since.
    const kept = row.pending_assignments.filter((p) => hasRegion(tenant, p.region_id))
    const added = issue(rows, { ...row, pending_assignments: kept })
    Object.assign(row, { status: 'superseded', superseded_by: added.id })
    return [201, added]
  }
  return null
}
