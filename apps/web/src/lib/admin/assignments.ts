import type { AssignmentOut, Member } from '@cute-little-spy/api-client'

import { ApiError } from '@/lib/api/errors'
import { UUID } from '@/lib/records/types'

import { formatDate } from './invitations'
import { ancestorsOf, type RegionRow } from './region-tree'

/**
 * Who covers which region (spec 002 T077; FR-036, FR-037). Nothing here calls
 * the API: see `server.ts` for the lists and `assignment-actions.ts` for the
 * changes.
 */

export const VIEWS = ['people', 'regions', 'withdrawn'] as const
export type View = (typeof VIEWS)[number]

export const readView = (value: string | string[] | undefined): View =>
  VIEWS.find((view) => view === value) ?? 'people'

/** How many people, regions or withdrawn assignments one page adds. */
export const PER_PAGE = 50

export function assignmentsHref(view: View, pages = 1): string {
  const query = new URLSearchParams()
  if (view !== 'people') query.set('view', view)
  if (pages > 1) query.set('pages', String(pages))
  return `/app/admin/assignments${query.size ? `?${query}` : ''}`
}

export type Held = {
  id: string
  regionId: string
  region: string
  personId: string
  /** The name, or the address of a person without one, or null without either. */
  person: string | null
  canSubmit: boolean
  since: string
}
export type Person = { id: string; name: string | null; email: string | null; held: Held[] }
export type Withdrawn = Omit<Held, 'personId' | 'regionId'> & {
  /** No longer in the team, so nobody can be named. */
  former: boolean
  until: string
}
export type Coverage = {
  people: Person[]
  /** Every region somebody is assigned to, with all its supervisors (D77). */
  regions: Array<{ region: RegionRow; held: Held[] }>
  /** Somebody covers every region, perhaps through a region above it. */
  allCovered: boolean
  withdrawn: Withdrawn[]
}

export function toCoverage(
  data: { members: Member[]; assignments: AssignmentOut[]; rows: RegionRow[] },
  viewer: { locale: string; timezone: string }
): Coverage {
  const { members, assignments, rows } = data
  const byName = new Intl.Collator(viewer.locale)
  const day = (at: string) => formatDate(viewer.locale, at, viewer.timezone)
  const known = new Map(members.map((member) => [member.user_id, member]))
  const order = new Map(rows.map((row, index) => [row.id, index]))

  const toHeld = (row: AssignmentOut): Held => {
    const member = known.get(row.user_id)
    return {
      id: row.id,
      regionId: row.region_id ?? '',
      region: (viewer.locale === 'ar' ? row.region_name_ar : row.region_name_en) ?? '',
      personId: row.user_id,
      person: member?.full_name || member?.email || null,
      canSubmit: row.can_submit,
      since: day(row.created_at)
    }
  }
  const inRegions = assignments.filter((row) => row.scope_type === 'region' && row.region_id)
  const place = (held: Held) => order.get(held.regionId) ?? rows.length
  const current = inRegions
    .filter((row) => !row.revoked_at)
    .map(toHeld)
    .sort((a, b) => place(a) - place(b))

  const people = members
    .filter((member) => member.role === 'field_supervisor')
    .map((member) => ({
      id: member.user_id,
      name: member.full_name || null,
      email: member.email || null,
      held: current.filter((held) => held.personId === member.user_id)
    }))
    // Who has nothing to work on comes first.
    .sort(
      (a, b) =>
        Number(a.held.length > 0) - Number(b.held.length > 0) ||
        byName.compare(a.name ?? a.email ?? '', b.name ?? b.email ?? '')
    )

  const covered = new Set(current.map((held) => held.regionId))
  const isCovered = (row: RegionRow) =>
    [row, ...ancestorsOf(rows, row.id)].some(({ id }) => covered.has(id))
  return {
    people,
    regions: rows
      .filter((row) => covered.has(row.id))
      .map((region) => ({
        region,
        held: current
          .filter((held) => held.regionId === region.id)
          .sort((a, b) => byName.compare(a.person ?? '', b.person ?? ''))
      })),
    allCovered: rows.length > 0 && rows.every(isCovered),
    withdrawn: inRegions
      .filter((row) => row.revoked_at)
      .sort((a, b) => b.revoked_at!.localeCompare(a.revoked_at!) || a.id.localeCompare(b.id))
      .map((row) => {
        const { id, region, person, canSubmit, since } = toHeld(row)
        const former = !known.has(row.user_id)
        return { id, region, person, canSubmit, since, former, until: day(row.revoked_at!) }
      })
  }
}

export type Problem =
  | 'region'
  | 'role'
  | 'already'
  | 'regionGone'
  | 'gone'
  | 'forbidden'
  | 'signedOut'
  | 'teamChanged'
  | 'failed'
  | 'unknown'
  | 'unknownWithdraw'

export type Refusal = { problems: Problem[] }
export type Answer = { done: true } | Refusal

export const refused = (...problems: Problem[]): Refusal => ({ problems })

export type NewAssignment = {
  user_id: string
  scope_type: 'region'
  region_id: string
  can_submit: boolean
}

/** One region for one person. A store is not offered and not sent (FR-038). */
export function readAssignment(form: FormData): { body: NewAssignment } | Refusal {
  const region = form.get('region_id')
  if (typeof region !== 'string' || !region) return refused('region')
  const user = form.get('user_id')
  const may = form.get('can_submit')
  if (!UUID.test(region) || typeof user !== 'string' || !UUID.test(user)) return refused('failed')
  if (may !== 'yes' && may !== 'no') return refused('failed')
  return {
    body: { user_id: user, scope_type: 'region', region_id: region, can_submit: may === 'yes' }
  }
}

/** The API's refusal of a change. No answer, or a broken one, is never "it failed". */
export function explainAssignment(cause: unknown, withdrawing = false): Refusal {
  const unknown = refused(withdrawing ? 'unknownWithdraw' : 'unknown')
  if (!(cause instanceof ApiError)) return unknown
  switch (cause.slug) {
    case 'assignment_role_invalid':
      return refused('role')
    case 'conflict':
      return refused(withdrawing ? 'failed' : 'already')
    case 'cross_tenant_reference':
      return refused('regionGone')
    case 'not_found':
      return refused('gone')
    case 'forbidden':
      return refused('forbidden')
    case 'unauthenticated':
      return refused('signedOut')
    default:
      return cause.problem.status >= 500 ? unknown : refused('failed')
  }
}
