import type { Member } from '@cute-little-spy/api-client'

import { ApiError } from '@/lib/api/errors'

import { asRole, canChange, type Role } from './access'
import { formatDate } from './invitations'

/**
 * Members as the page shows them, and the words a refusal leads to (spec 002
 * T072; US4). Nothing here calls the API: see `server.ts` for the list and
 * `member-actions.ts` for the changes.
 */

export type MemberRow = {
  id: string
  name: string | null
  email: string | null
  role: Role
  joined: string
  assignmentCount: number
  self: boolean
  canManage: boolean
  offeredRoles: Role[]
}

/** An Admin has no say over an Owner's row; an Analyst over none (T067). */
export const canManageMember = (viewer: Role | null, target: Role): boolean =>
  canChange(viewer, 'members') && !(viewer === 'admin' && target === 'owner')

const ALL_ROLES: readonly Role[] = ['owner', 'admin', 'analyst', 'viewer', 'field_supervisor']

/** The roles a change may offer: never the current one, and Owner only to an Owner. */
export function rolesToOffer(viewer: Role | null, current: Role): Role[] {
  if (!canChange(viewer, 'members')) return []
  return ALL_ROLES.filter((role) => role !== current && (role !== 'owner' || viewer === 'owner'))
}

export function toMemberRow(
  member: Member,
  viewer: { role: Role | null; viewerId: string | null; locale: string; timezone: string }
): MemberRow {
  const canManage = canManageMember(viewer.role, member.role)
  return {
    id: member.user_id,
    name: member.full_name || null,
    email: member.email || null,
    role: member.role,
    joined: formatDate(viewer.locale, member.created_at, viewer.timezone),
    assignmentCount: member.assignment_count ?? 0,
    self: viewer.viewerId !== null && member.user_id === viewer.viewerId,
    canManage,
    offeredRoles: canManage ? rolesToOffer(viewer.role, member.role) : []
  }
}

/** What the handover dialog needs: who can be chosen, and who could undo it. */
export type Transfer = {
  people: {
    id: string
    person: string
    /** Tells two people with one name apart. */
    label: string
    /** How many a Field Supervisor gives up with that role; null for the others. */
    assignmentsEnd: number | null
  }[]
  /** The team has an Owner besides the viewer. */
  otherOwner: boolean
}

/** Every member but the Owners; null where there is nothing to offer (FR-034). */
export function toTransfer(
  members: Member[],
  viewer: { role: Role | null; viewerId: string | null },
  noEmail: string
): Transfer | null {
  if (viewer.role !== 'owner' || !viewer.viewerId) return null
  const nameOf = (member: Member) => member.full_name || member.email || noEmail
  const others = members.filter((member) => member.user_id !== viewer.viewerId)
  const free = others.filter((member) => member.role !== 'owner')
  if (!free.length) return null
  const names = free.map(nameOf)
  return {
    people: free.map((member, index) => {
      const person = names[index]!
      const shared = names.filter((name) => name === person).length > 1
      return {
        id: member.user_id,
        person,
        label: shared && member.full_name && member.email ? `${person} (${member.email})` : person,
        assignmentsEnd: member.role === 'field_supervisor' ? (member.assignment_count ?? 0) : null
      }
    }),
    otherOwner: free.length < others.length
  }
}

export function membersHref(pages = 1): string {
  return `/app/admin/members${pages > 1 ? `?pages=${pages}` : ''}`
}

export type Problem =
  | 'role'
  | 'newOwner'
  | 'forbidden'
  | 'lastOwner'
  | 'changed'
  | 'gone'
  | 'signedOut'
  | 'teamChanged'
  | 'failed'
  | 'unknown'
  | 'unknownRemove'
  | 'unknownTransfer'

export type Refusal = { problems: Problem[] }
export type Answer = { done: true } | Refusal

/** The team the page was opened for: every change names it (FR-041). */
export type Team = { id: string; name: string | null }

/** A member that can be acted on, as the dialogs need them. */
export type MemberTarget = {
  id: string
  person: string
  role: Role
  assignmentCount: number
  self: boolean
  offeredRoles: Role[]
}

export type Notice =
  | { done: 'changed'; person: string; role: Role }
  | { done: 'removed' | 'transferred'; person: string }
  | { refusal: Refusal; person: string }

export const refused = (...problems: Problem[]): Refusal => ({ problems })

const text = (form: FormData, name: string) => {
  const value = form.get(name)
  return typeof value === 'string' ? value.trim() : ''
}

/** The role the dialog chose, or the one field that is wrong. */
export function readRoleChange(form: FormData): { body: { role: Role } } | Refusal {
  const role = asRole(text(form, 'role'))
  return role ? { body: { role } } : refused('role')
}

/** The API's refusal of a change. No answer, or a broken one, is never "it failed". */
export function explainMember(
  cause: unknown,
  unknown: 'unknown' | 'unknownRemove' | 'unknownTransfer' = 'unknown'
): Refusal {
  if (!(cause instanceof ApiError)) return refused(unknown)
  switch (cause.slug) {
    case 'forbidden':
      return refused('forbidden')
    case 'unauthenticated':
      return refused('signedOut')
    case 'last_owner_protected':
      return refused('lastOwner')
    case 'conflict':
      return refused('changed')
    case 'not_found':
      return refused('gone')
    default:
      return refused(cause.problem.status >= 500 ? unknown : 'failed')
  }
}
