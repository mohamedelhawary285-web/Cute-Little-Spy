import { describe, expect, it } from 'vitest'

import {
  adminPagesFor,
  asRole,
  canChange,
  canManageInvitation,
  canRead,
  rolesToInvite,
  type AdminPage,
  type Role
} from '../access'

const ROLES: Role[] = ['owner', 'admin', 'analyst', 'viewer', 'field_supervisor']

// contracts/ui-contract.md, "Pages in the app", row by row.
const TABLE: Array<[AdminPage, Role[], Role[]]> = [
  ['members', ['owner', 'admin', 'analyst'], ['owner', 'admin']],
  ['invitations', ['owner', 'admin'], ['owner', 'admin']],
  ['regions', ['owner', 'admin', 'analyst'], ['owner', 'admin']],
  ['assignments', ['owner', 'admin', 'analyst'], ['owner', 'admin']],
  ['audit', ['owner', 'admin'], []]
]

describe('who may open an administration page', () => {
  it.each(TABLE)('%s', (page, readers, changers) => {
    expect(ROLES.filter((role) => canRead(role, page))).toEqual(readers)
    expect(ROLES.filter((role) => canChange(role, page))).toEqual(changers)
    expect(canRead(null, page)).toBe(false)
    expect(canChange(null, page)).toBe(false)
  })
})

describe('the Administration group', () => {
  it('lists only pages that are built and that the role may read', () => {
    const all = ['members', 'invitations', 'regions', 'assignments', 'audit']
    expect(adminPagesFor('owner')).toEqual(all)
    expect(adminPagesFor('admin')).toEqual(all)
    expect(adminPagesFor('analyst')).toEqual(['members', 'regions', 'assignments'])
    for (const role of ['viewer', 'field_supervisor', null] as const) {
      expect(adminPagesFor(role)).toEqual([])
    }
  })
})

describe('the roles a person may invite', () => {
  it('leaves Owner to an Owner', () => {
    expect(rolesToInvite('owner')).toEqual([
      'owner',
      'admin',
      'analyst',
      'viewer',
      'field_supervisor'
    ])
    expect(rolesToInvite('admin')).toEqual(['admin', 'analyst', 'viewer', 'field_supervisor'])
    for (const role of ['analyst', 'viewer', 'field_supervisor', null] as const) {
      expect(rolesToInvite(role)).toEqual([])
    }
  })

  it('decides sending again and revoking too', () => {
    expect(canManageInvitation('owner', 'owner')).toBe(true)
    expect(canManageInvitation('admin', 'owner')).toBe(false)
    expect(canManageInvitation('admin', 'admin')).toBe(true)
    expect(canManageInvitation('analyst', 'viewer')).toBe(false)
  })
})

describe('a role as the API gives it', () => {
  it('is one of the five, or none', () => {
    expect(ROLES.map(asRole)).toEqual(ROLES)
    for (const value of ['superuser', '', null, undefined, 1, 'toString']) {
      expect(asRole(value)).toBeNull()
    }
  })
})
