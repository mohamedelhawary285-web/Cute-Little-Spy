/**
 * The activity log for the mock API (spec 002 T090; contracts/http-api.md
 * "GET /audit-log"). Called by `mock-admin.mjs`, whose header explains the
 * words in a tenant id. Only an Owner or Admin gets an answer.
 *
 * Every person here is a sentinel (`Sentinel ...`): a page that must not show
 * the log is checked for that word. People and regions that still exist are
 * those of `mock-admin.mjs` and, in a `tree` tenant, `mock-regions.mjs`.
 *
 * Middle words of the tenant id, as in `owner-short-<uuid>`:
 *
 *   *-quiet-*   nothing has happened yet
 *   *-fresh-*   one entry at the first moment of today in Riyadh, and one at
 *               the last second of yesterday
 *   *-unread-*  the list answers 500
 *   *-short-*   the first page loads, every later one answers 500
 *   *-nofile-*  the list loads, the CSV answers 500
 *   *-held-*    the list does not answer until it is mended
 *
 * For the tests only, by the same tenant id:
 *
 *   POST /audit-log/mend   ends the failure, and answers what was held
 *   GET  /audit-log/asked  the query of every `GET /audit-log` so far
 */

import { MEMBER_IDS, regionId, tenantParts } from './mock-regions.mjs'

/** As `COLUMNS` in apps/api/src/api/routers/audit.py. */
const COLUMNS = [
  'id',
  'created_at',
  'actor_id',
  'actor_type',
  'action',
  'entity_type',
  'entity_id',
  'metadata',
  'actor_name',
  'actor_erased'
]
/** Smaller than the API's, so that the seed has three pages whatever is asked. */
const PAGE = 20
const MOST = 200
const DAY = 86_400_000

const id = (start) => `${start}-0000-4000-8000-000000000001`
const OWNER = { actor_id: MEMBER_IDS.owner, actor_name: 'Sentinel Owner' }
const ADMIN = { actor_id: MEMBER_IDS.admin, actor_name: 'Sentinel Admin' }
/** Left the team, and still has a name. */
const FORMER = { actor_id: id('bbbbbbbb'), actor_name: 'Sentinel Former' }
const erased = (start) => ({ actor_id: id(start), actor_name: null, actor_erased: true })
const NOBODY = { actor_id: null, actor_type: 'system', actor_name: null }

/** `at` is a day and time in Riyadh, which has no clock change. */
const entry = (at, actor, action, entity_type, metadata = {}) => ({
  id: 0,
  created_at: new Date(`${at}+03:00`).toISOString().replace('.000Z', 'Z'),
  actor_id: null,
  actor_type: 'user',
  action,
  entity_type,
  entity_id: id('eeeeeeee'),
  metadata,
  actor_name: null,
  actor_erased: false,
  ...actor
})
/** The API numbers entries as they are written, so the newest has the highest. */
const numbered = (entries) => entries.map((e, n) => ({ ...e, id: 1000 + entries.length - n }))

const review = (to_state, reason = null) => ({ from_state: 'in_review', to_state, reason })
const field = { user_id: MEMBER_IDS.field_supervisor, scope_type: 'region' }

/** Newest first, as the API lists them: 16 of all kinds, then 34 invitations. */
const fullSeed = () =>
  numbered([
    entry('2026-11-21T14:05:59', OWNER, 'membership.role_changed', 'membership', {
      user_id: MEMBER_IDS.analyst,
      from_role: 'viewer',
      to_role: 'analyst'
    }),
    entry(
      '2026-11-21T13:40:00',
      ADMIN,
      'review.rejected',
      'prices',
      review('rejected', 'The photo, "front", shows another product. الصورة لمنتج آخر.')
    ),
    entry('2026-11-21T11:12:00', NOBODY, 'review.auto_approved', 'products', review('approved')),
    entry('2026-11-21T09:30:00', FORMER, 'invitation.created', 'invitation', {
      role: 'field_supervisor',
      regions: 1
    }),
    entry('2026-11-20T17:22:00', erased('a3f91c02'), 'membership.removed', 'membership', {
      user_id: id('5c20d7e1'),
      role: 'viewer'
    }),
    entry('2026-11-20T16:58:00', erased('07be44d1'), 'assignment.granted', 'user_assignment', {
      ...field,
      region_id: regionId(1)
    }),
    entry('2026-11-20T10:03:00', OWNER, 'region.deleted', 'region', {
      name_en: 'Sentinel Oldtown',
      parent_region_id: null
    }),
    entry('2026-11-20T09:10:00', OWNER, 'assignment.revoked', 'user_assignment', {
      ...field,
      region_id: id('ffffffff')
    }),
    entry('2026-11-20T09:00:00', OWNER, 'assignment.revoked', 'user_assignment', {
      reason: 'role_changed',
      user_id: MEMBER_IDS.analyst,
      from_role: 'field_supervisor',
      to_role: 'analyst'
    }),
    entry('2026-11-20T08:50:00', NOBODY, 'invitation.account_created', 'invitation'),
    entry('2026-11-20T08:40:00', ADMIN, 'report.exported', 'report'),
    entry('2026-11-20T08:30:00', OWNER, 'membership.ownership_transferred', 'membership', {
      from_user_id: MEMBER_IDS.owner,
      to_user_id: MEMBER_IDS.admin
    }),
    entry('2026-11-20T00:00:00', ADMIN, 'market_data.created', 'locations'),
    entry('2026-11-19T23:59:59', ADMIN, 'market_data.created', 'campaigns'),
    entry(
      '2026-11-19T12:00:00',
      { actor_id: id('99999999'), entity_id: regionId(4) },
      'region.updated',
      'region',
      { changes: ['parent_region_id'] }
    ),
    entry('2026-11-19T11:00:00', OWNER, 'tenant.auto_approval_changed', 'tenant', {
      before: { auto_approve_enabled: false },
      after: { auto_approve_enabled: true }
    }),
    // 28 on the 5th and 6 on the 1st of October.
    ...Array.from({ length: 34 }, (_, n) =>
      entry(
        `2026-10-0${n < 28 ? 5 : 1}T12:${String(59 - n).padStart(2, '0')}:00`,
        OWNER,
        'invitation.created',
        'invitation',
        { role: 'viewer', regions: 0 }
      )
    )
  ])

/** The day in Riyadh, some days from now. */
const riyadhDay = (days) =>
  new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Riyadh' }).format(Date.now() + days * DAY)
const freshSeed = () =>
  numbered([
    entry(`${riyadhDay(0)}T00:00:00`, OWNER, 'region.created', 'region'),
    entry(`${riyadhDay(-1)}T23:59:59`, ADMIN, 'region.updated', 'region')
  ])

/** An instant with an offset, or NaN: the API refuses a time without one. */
const instant = (raw) =>
  /^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?(Z|[+-]\d\d:\d\d)$/.test(raw) ? Date.parse(raw) : NaN

const cell = (value) => {
  const text =
    value === null ? '' : typeof value === 'object' ? JSON.stringify(value) : String(value)
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text
}
const toCsv = (rows) =>
  `\uFEFF${[COLUMNS, ...rows.map((row) => COLUMNS.map((name) => row[name]))]
    .map((line) => `${line.map(cell).join(',')}\r\n`)
    .join('')}`

const states = new Map()
function stateOf(tenant) {
  if (!states.has(tenant)) {
    let mend
    const mended = new Promise((done) => (mend = done))
    states.set(tenant, { asked: [], fixed: false, mended, mend })
  }
  return states.get(tenant)
}

function list(get, seed, broken) {
  const [action, from, to, cursor] = ['action', 'from', 'to', 'cursor'].map(get)
  const [start, end] = [from, to].map((raw) => (raw === null ? null : instant(raw)))
  const limit = get('limit') ?? '50'
  const at = cursor === null ? 0 : seed.findIndex((e) => String(e.id) === cursor) + 1
  if (
    (action !== null && !/^[a-z][a-z_]*\.[a-z][a-z_]*$/.test(action)) ||
    Number.isNaN(start) ||
    Number.isNaN(end) ||
    (start !== null && end !== null && start > end) ||
    !/^\d{1,3}$/.test(limit) ||
    Number(limit) < 1 ||
    Number(limit) > MOST ||
    (cursor !== null && at === 0) ||
    ![null, 'json', 'csv'].includes(get('format'))
  )
    return [422, 'validation_failed']

  const kept = (e) =>
    (action === null || e.action === action) &&
    (start === null || Date.parse(e.created_at) >= start) &&
    (end === null || Date.parse(e.created_at) < end)

  if (get('format') === 'csv') {
    if (broken('nofile')) return [500, 'internal_error']
    return [
      200,
      toCsv(seed.filter(kept)),
      {
        'content-type': 'text/csv; charset=utf-8',
        'content-disposition': 'attachment; filename="audit-log-20261121T120000Z.csv"'
      }
    ]
  }
  if (broken('unread') || (broken('short') && cursor !== null)) return [500, 'internal_error']
  const rest = seed.slice(at).filter(kept)
  const items = rest.slice(0, Math.min(Number(limit), PAGE))
  return [200, { items, next_cursor: rest.length > items.length ? String(items.at(-1).id) : null }]
}

/**
 * `[status, body, headers]` or a promise of it, and null (never a promise)
 * when not ours. A CSV body is a string, which must be sent as it is.
 */
export function answerAudit(method, url, manager, tenant = '') {
  const [, kind, tool, more] = url.pathname.split('/')
  if (kind !== 'audit-log' || more) return null
  if (!manager) return [403, 'forbidden']
  const state = stateOf(tenant)
  if (method === 'POST' && tool === 'mend') {
    state.fixed = true
    state.mend()
    return [204, null]
  }
  if (method !== 'GET') return null
  if (tool === 'asked') return [200, state.asked]
  if (tool) return null

  state.asked.push(Object.fromEntries(url.searchParams))
  const { middles } = tenantParts(tenant)
  const broken = (word) => middles.includes(word) && !state.fixed
  const seed = middles.includes('quiet') ? [] : middles.includes('fresh') ? freshSeed() : fullSeed()
  const answer = () => list((name) => url.searchParams.get(name), seed, broken)
  return broken('held') ? state.mended.then(answer) : answer()
}
