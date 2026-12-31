import type { Member } from '@cute-little-spy/api-client'
import { describe, expect, it } from 'vitest'

import ar from '../../../../messages/ar.json'
import en from '../../../../messages/en.json'
import { ApiError } from '../../api/errors'
import {
  canManageMember,
  explainMember,
  membersHref,
  readRoleChange,
  rolesToOffer,
  toMemberRow,
  toTransfer
} from '../members'

const RIYADH = 'Asia/Riyadh'
const ID = 'a2f6f0a4-0000-4000-8000-000000000001'

const saved = (more: Partial<Member> = {}) =>
  ({
    user_id: ID,
    full_name: 'Omar Haddad',
    email: 'omar@dune.example',
    role: 'field_supervisor',
    created_at: '2026-04-01T08:00:00Z',
    assignment_count: 2,
    ...more
  }) as Member
const owner = { role: 'owner', viewerId: ID, locale: 'en', timezone: RIYADH } as const

describe('a row', () => {
  it('says what the page needs, and marks only the signed-in person', () => {
    expect(toMemberRow(saved(), owner)).toEqual({
      id: ID,
      name: 'Omar Haddad',
      email: 'omar@dune.example',
      role: 'field_supervisor',
      joined: '1 Apr 2026',
      assignmentCount: 2,
      self: true,
      canManage: true,
      offeredRoles: ['owner', 'admin', 'analyst', 'viewer']
    })
    expect(toMemberRow(saved(), { ...owner, viewerId: 'someone-else' }).self).toBe(false)
    expect(toMemberRow(saved(), { ...owner, viewerId: null }).self).toBe(false)
  })
  it('keeps a missing name and a missing address as nulls', () => {
    const row = toMemberRow(saved({ full_name: null, email: null }), owner)
    expect(row).toMatchObject({ name: null, email: null })
  })
})

describe('who may act', () => {
  it('gives an Admin no say over an Owner, and an Analyst none anywhere', () => {
    expect(canManageMember('admin', 'owner')).toBe(false)
    expect(canManageMember('admin', 'viewer')).toBe(true)
    expect(canManageMember('owner', 'owner')).toBe(true)
    expect(canManageMember('analyst', 'viewer')).toBe(false)
    expect(canManageMember(null, 'viewer')).toBe(false)
  })
  it('never offers the current role, and Owner only to an Owner', () => {
    expect(rolesToOffer('owner', 'admin')).toEqual([
      'owner',
      'analyst',
      'viewer',
      'field_supervisor'
    ])
    expect(rolesToOffer('admin', 'viewer')).toEqual(['admin', 'analyst', 'field_supervisor'])
    expect(rolesToOffer('owner', 'owner')).toEqual([
      'admin',
      'analyst',
      'viewer',
      'field_supervisor'
    ])
    expect(rolesToOffer('analyst', 'viewer')).toEqual([])
  })
})

describe('the address of the page', () => {
  it('names only what it knows', () => {
    expect(membersHref()).toBe('/app/admin/members')
    expect(membersHref(2)).toBe('/app/admin/members?pages=2')
  })
})

describe('the form', () => {
  const form = (role?: string) => {
    const data = new FormData()
    if (role !== undefined) data.set('role', role)
    return data
  }
  it('takes a role, or names the one field that is wrong', () => {
    expect(readRoleChange(form('viewer'))).toEqual({ body: { role: 'viewer' } })
    expect(readRoleChange(form())).toEqual({ problems: ['role'] })
    expect(readRoleChange(form('root'))).toEqual({ problems: ['role'] })
  })
})

describe('who ownership can be handed to', () => {
  const viewer = { role: 'owner' as const, viewerId: 'me' }
  const me = saved({ user_id: 'me', role: 'owner' })
  const one = (user_id: string, more: Partial<Member> = {}) =>
    saved({ user_id, full_name: user_id, email: `${user_id}@x.example`, role: 'viewer', ...more })

  it('is everybody but the Owners, whatever their role', () => {
    const found = toTransfer([me, one('a'), one('b', { role: 'admin' })], viewer, 'none')
    expect(found).toEqual({
      people: [
        { id: 'a', person: 'a', label: 'a', assignmentsEnd: null },
        { id: 'b', person: 'b', label: 'b', assignmentsEnd: null }
      ],
      otherOwner: false
    })
    const second = toTransfer([me, one('a'), one('b', { role: 'owner' })], viewer, 'none')
    expect(second!.people.map((p) => p.id)).toEqual(['a'])
    expect(second!.otherOwner).toBe(true)
  })
  it('knows what a Field Supervisor gives up', () => {
    const field = one('a', { role: 'field_supervisor', assignment_count: 3 })
    expect(toTransfer([me, field], viewer, 'none')!.people[0]!.assignmentsEnd).toBe(3)
  })
  it('tells two people with one name apart, and names the nameless', () => {
    const found = toTransfer(
      [
        me,
        one('a', { full_name: 'Sara' }),
        one('b', { full_name: 'Sara' }),
        one('c', { full_name: null }),
        one('d', { full_name: null, email: null })
      ],
      viewer,
      'none'
    )
    expect(found!.people.map((p) => p.label)).toEqual([
      'Sara (a@x.example)',
      'Sara (b@x.example)',
      'c@x.example',
      'none'
    ])
    expect(found!.people[0]!.person).toBe('Sara')
  })
  it('is nobody for the other roles, or in a team of one', () => {
    for (const role of ['admin', 'analyst', 'viewer', null] as const)
      expect(toTransfer([me, one('a')], { role, viewerId: 'me' }, 'none')).toBeNull()
    expect(toTransfer([me, one('a')], { role: 'owner', viewerId: null }, 'none')).toBeNull()
    expect(toTransfer([me], viewer, 'none')).toBeNull()
  })
})

describe('a refusal', () => {
  const refusal = (slug: string, status: number) =>
    explainMember(new ApiError({ type: `/problems/${slug}`, title: slug, status }))

  it.each([
    ['last_owner_protected', 409, 'lastOwner'],
    ['conflict', 409, 'changed'],
    ['not_found', 404, 'gone'],
    ['forbidden', 403, 'forbidden'],
    ['unauthenticated', 401, 'signedOut'],
    ['unexpected', 400, 'failed']
  ])('%s (%i) is %s', (slug, status, problem) => {
    expect(refusal(slug, status)).toEqual({ problems: [problem] })
  })
  it('never says that a lost answer failed', () => {
    expect(explainMember(new TypeError('fetch failed'))).toEqual({ problems: ['unknown'] })
    expect(explainMember(new TypeError('fetch failed'), 'unknownRemove')).toEqual({
      problems: ['unknownRemove']
    })
    expect(refusal('unexpected', 502)).toEqual({ problems: ['unknown'] })
  })
})

it('has the same texts in both languages', () => {
  const names = (value: object, path = ''): string[] =>
    Object.entries(value).flatMap(([key, inner]) =>
      typeof inner === 'string' ? `${path}${key}` : names(inner, `${path}${key}.`)
    )
  expect(names(ar.Admin.members)).toEqual(names(en.Admin.members))
})
