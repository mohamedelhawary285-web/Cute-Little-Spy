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
 */

import { randomUUID } from 'node:crypto'

import { roleOf } from './mock-regions.mjs'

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
  if (!tenants.has(tenant)) tenants.set(tenant, tenant.startsWith('uninvited-') ? [] : seed())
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
    const added = issue(rows, row)
    Object.assign(row, { status: 'superseded', superseded_by: added.id })
    return [201, added]
  }
  return null
}
