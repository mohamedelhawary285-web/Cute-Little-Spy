/**
 * Who sees what in Administration (spec 002 FR-042; contracts/ui-contract.md
 * "Pages in the app"). It decides what is OFFERED. The API and the database
 * decide every request on their own.
 */

export type Role = 'owner' | 'admin' | 'analyst' | 'viewer' | 'field_supervisor'
export type AdminPage = 'members' | 'invitations' | 'regions' | 'assignments' | 'audit'

const MANAGERS: readonly Role[] = ['owner', 'admin']
const READERS: readonly Role[] = ['owner', 'admin', 'analyst']

const RULES: Record<AdminPage, { read: readonly Role[]; change: readonly Role[] }> = {
  members: { read: READERS, change: MANAGERS },
  invitations: { read: MANAGERS, change: MANAGERS },
  regions: { read: READERS, change: MANAGERS },
  assignments: { read: READERS, change: MANAGERS },
  audit: { read: MANAGERS, change: [] }
}

/** The pages that exist. A page joins the menu in the task that builds it (T035, T072, T076, T077, T094). */
const BUILT = [
  'members',
  'invitations',
  'regions',
  'assignments',
  'audit'
] as const satisfies readonly AdminPage[]
export type BuiltAdminPage = (typeof BUILT)[number]

const ROLES: readonly string[] = ['owner', 'admin', 'analyst', 'viewer', 'field_supervisor']

/** A role as `/me` gives it; anything unknown is no role, which may do nothing. */
export const asRole = (value: unknown): Role | null =>
  typeof value === 'string' && ROLES.includes(value) ? (value as Role) : null

export const canRead = (role: Role | null, page: AdminPage) =>
  role !== null && RULES[page].read.includes(role)

export const canChange = (role: Role | null, page: AdminPage) =>
  role !== null && RULES[page].change.includes(role)

/** The entries of the Administration group, in the order of the design. */
export const adminPagesFor = (role: Role | null): BuiltAdminPage[] =>
  BUILT.filter((page) => canRead(role, page))

/** The roles this person may give in an invitation: only an Owner invites an Owner (FR-014). */
export function rolesToInvite(role: Role | null): Role[] {
  if (!canChange(role, 'invitations')) return []
  const others: Role[] = ['admin', 'analyst', 'viewer', 'field_supervisor']
  return role === 'owner' ? ['owner', ...others] : others
}

/** Sending again and revoking follow the same rule as inviting. */
export const canManageInvitation = (role: Role | null, invited: Role) =>
  rolesToInvite(role).includes(invited)
