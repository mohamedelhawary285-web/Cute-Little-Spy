import type { Invitation } from '@cute-little-spy/api-client'

import { ApiError } from '@/lib/api/errors'
import { UUID } from '@/lib/records/types'

import { asRole, canManageInvitation, type Role } from './access'

/**
 * Invitations as the page shows them, and the words a refusal leads to (spec
 * 002 T047; FR-014 to FR-022). Nothing here calls the API: see `server.ts` for
 * the list and `invitation-actions.ts` for the changes.
 */

export const STATUSES = ['pending', 'accepted', 'expired', 'revoked', 'superseded'] as const
export type InvitationStatus = (typeof STATUSES)[number]

export const EMAIL_LOCALES = ['en', 'ar'] as const
export type EmailLocale = (typeof EMAIL_LOCALES)[number]

/** One row. An erased address never leaves the server, not even its placeholder. */
export type InvitationRow = {
  id: string
  email: string | null
  role: Role
  status: InvitationStatus
  sent: string
  expires: string
  by: string | null
  notSent: boolean
  /** The names of the planned regions that still exist (T078). */
  regions: string[]
  /** Planned regions, and those that were gone when the person joined. */
  planned: number
  skipped: number
  canResend: boolean
  canRevoke: boolean
}

/** The day of a moment in the customer's timezone: "10 Sep 2026", "10 سبتمبر 2026". */
export function formatDate(locale: string, at: string, timeZone: string): string {
  const parts = new Intl.DateTimeFormat(
    `${locale === 'ar' ? 'ar' : 'en-US'}-u-ca-gregory-nu-latn`,
    {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
      timeZone
    }
  ).formatToParts(new Date(at))
  const part = (type: string) => parts.find((p) => p.type === type)?.value ?? ''
  return `${part('day')} ${part('month')} ${part('year')}`
}

/** A clock time in the customer's timezone, rounded up so that it is never too early. */
export function formatClock(at: string, timeZone: string): string {
  return new Intl.DateTimeFormat('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZone
  }).format(new Date(Math.ceil(Date.parse(at) / 60_000) * 60_000))
}

export function toRow(
  invitation: Invitation,
  viewer: { role: Role | null; locale: string; timezone: string },
  regionNames: ReadonlyMap<string, string> = new Map()
): InvitationRow {
  const { id, role, status } = invitation
  const manages = !invitation.email_erased && canManageInvitation(viewer.role, role)
  return {
    id,
    email: invitation.email_erased ? null : invitation.email,
    role,
    status,
    sent: formatDate(viewer.locale, invitation.created_at, viewer.timezone),
    expires: formatDate(viewer.locale, invitation.expires_at, viewer.timezone),
    by: invitation.invited_by_name || null,
    notSent: invitation.email_status === 'failed',
    regions: invitation.pending_assignments.flatMap(
      ({ region_id }) => regionNames.get(region_id ?? '') ?? []
    ),
    planned: invitation.pending_assignments.length,
    skipped: invitation.skipped_regions,
    canResend: manages && (status === 'pending' || status === 'expired'),
    canRevoke: manages && status === 'pending'
  }
}

type Param = string | string[] | undefined

/** The status named in the address, or null for all of them. */
export const readStatus = (value: Param): InvitationStatus | null =>
  STATUSES.find((status) => status === value) ?? null

export const MOST_PAGES = 100

/** How many pages of the list are open. */
export function readPages(value: Param): number {
  const pages = typeof value === 'string' && /^\d{1,3}$/.test(value) ? Number(value) : 1
  return Math.min(Math.max(pages, 1), MOST_PAGES)
}

export function invitationsHref(status: InvitationStatus | null, pages = 1): string {
  const query = new URLSearchParams()
  if (status) query.set('status', status)
  if (pages > 1) query.set('pages', String(pages))
  return `/app/admin/invitations${query.size ? `?${query}` : ''}`
}

export type FieldProblem = 'address' | 'role' | 'exists' | 'member' | 'regions'
export type Problem =
  | FieldProblem
  | 'conflict'
  | 'failed'
  | 'forbidden'
  | 'limited'
  | 'signedOut'
  | 'teamChanged'
  | 'unknown'

/** Why nothing was changed, or why nobody can tell. */
export type Refusal = {
  problems: Problem[]
  /** `limited`: when the next email can go. */
  retryAt?: string
  /** `conflict`: what the invitation is now, when that could be read. */
  status?: InvitationStatus | null
}
export type Answer =
  | {
      done: true
      /** Sent again: how many planned regions no longer exist and were left out. */
      dropped?: number
    }
  | Refusal

export const refused = (...problems: Problem[]): Refusal => ({ problems })

/** The rule of the API and of the database (`invitations.email`). */
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
const text = (form: FormData, name: string) => {
  const value = form.get(name)
  return typeof value === 'string' ? value.trim() : ''
}

export type PlannedRegion = { scope_type: 'region'; region_id: string; can_submit: boolean }

/** The regions the dialog chose, as it wrote them, or null when they are not that. */
function readPlanned(value: string): PlannedRegion[] | null {
  if (!value) return []
  try {
    const chosen: unknown = JSON.parse(value)
    if (!Array.isArray(chosen)) return null
    const planned = chosen.map((one: { region_id?: unknown; can_submit?: unknown } | null) =>
      typeof one?.region_id === 'string' &&
      UUID.test(one.region_id) &&
      typeof one.can_submit === 'boolean'
        ? { scope_type: 'region' as const, region_id: one.region_id, can_submit: one.can_submit }
        : null
    )
    return planned.every((one) => one !== null) ? planned : null
  } catch {
    return null
  }
}

export type InviteBody = {
  email: string
  role: Role
  locale: EmailLocale
  pending_assignments?: PlannedRegion[]
}

/** What the dialog sends, or every field that is wrong. Only a Field Supervisor gets regions. */
export function readInvite(form: FormData): { body: InviteBody } | Refusal {
  const email = text(form, 'email')
  const role = asRole(text(form, 'role'))
  const locale = EMAIL_LOCALES.find((known) => known === text(form, 'locale'))
  const problems: Problem[] = []
  if (email.length > 320 || !EMAIL.test(email)) problems.push('address')
  if (!role) problems.push('role')
  if (problems.length || !role) return { problems }
  const planned = role === 'field_supervisor' ? readPlanned(text(form, 'regions')) : []
  if (!locale || !planned) return refused('failed')
  return {
    body: { email, role, locale, ...(planned.length ? { pending_assignments: planned } : {}) }
  }
}

/** The API's refusal of a change. No answer, or a broken one, is never "it failed". */
export function explain(cause: unknown, now = Date.now()): Refusal {
  if (!(cause instanceof ApiError)) return refused('unknown')
  switch (cause.slug) {
    case 'invitation_exists':
      return refused('exists')
    case 'already_member':
      return refused('member')
    case 'planned_regions_invalid':
      return refused('regions')
    case 'forbidden':
      return refused('forbidden')
    case 'unauthenticated':
      return refused('signedOut')
    case 'conflict':
    case 'not_found':
      return refused('conflict')
    case 'rate_limited':
      return {
        problems: ['limited'],
        retryAt: new Date(now + (cause.retryAfter ?? 60) * 1000).toISOString()
      }
    case 'validation_failed': {
      const errors = Array.isArray(cause.problem.errors) ? cause.problem.errors : []
      const email = errors.some((error: { field?: unknown } | null) => error?.field === 'email')
      return refused(email ? 'address' : 'failed')
    }
    default:
      return refused(cause.problem.status >= 500 ? 'unknown' : 'failed')
  }
}
