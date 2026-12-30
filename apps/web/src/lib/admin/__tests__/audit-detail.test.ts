import { describe, expect, it } from 'vitest'

import { detailOf } from '../audit-detail'

/** What an entry says about its subject (spec 002 T094), whatever its metadata holds. */

const HERE = 'a0000000-0000-4000-8000-000000000001'
const NAMELESS = 'a0000000-0000-4000-8000-000000000002'
const GONE = '5c20d7e1-0000-4000-8000-000000000001'
const REGION = 'eeeeeeee-0000-4000-8000-000000000001'

const names = {
  people: new Map([
    [HERE, 'Reem'],
    [NAMELESS, '']
  ]),
  regions: new Map([[REGION, 'North Riyadh']])
}
const NONE = { people: null, regions: null }

const detail = (action: string, metadata: unknown, more: object = {}, known: object = names) =>
  detailOf(
    {
      id: 1,
      created_at: '2026-12-20T09:00:00Z',
      actor_id: null,
      actor_type: 'user',
      action,
      entity_type: 'prices',
      entity_id: REGION,
      metadata,
      actor_name: null,
      actor_erased: false,
      ...more
    } as Parameters<typeof detailOf>[0],
    known as Parameters<typeof detailOf>[1]
  )

const OF_EACH = [
  'membership.role_changed',
  'membership.removed',
  'membership.ownership_transferred',
  'invitation.created',
  'assignment.granted',
  'assignment.revoked',
  'tenant.auto_approval_changed',
  'tenant.settings_changed',
  'report.exported'
]

describe('the subject of an entry', () => {
  it('is named, gone, or a code when nobody can tell', () => {
    const person = (id: string, known: object = names) =>
      detail('membership.ownership_transferred', { to_user_id: id }, {}, known)
    expect(person(HERE)).toEqual({ kind: 'handover', person: { kind: 'named', name: 'Reem' } })
    expect(person(GONE)).toMatchObject({ person: { kind: 'gone', code: '5c20d7e1' } })
    expect(person(GONE, NONE)).toMatchObject({ person: { kind: 'code', code: '5c20d7e1' } })
    // In the team, without a name: not "no longer in the team".
    expect(person(NAMELESS)).toMatchObject({ person: { kind: 'code', code: 'a0000000' } })
  })

  it('is a deleted region by the name the entry kept', () => {
    const region = (metadata: object, known: object = names) =>
      detail('region.deleted', metadata, { entity_id: GONE }, known)
    const named = { kind: 'region', region: { kind: 'named', name: 'Oldtown' } }
    expect(region({ name_en: 'Oldtown' })).toEqual(named)
    expect(region({ name_en: 'Oldtown' }, NONE)).toEqual(named)
    expect(region({ name_en: 7 })).toMatchObject({ region: { kind: 'gone' } })
  })
})

describe('strange metadata', () => {
  const strange = [{}, null, 'x', 7, [], { user_id: 7, role: {}, from_role: 'boss' }]
  const nested = [
    { before: null, after: 'x' },
    { user_id: '../x', to_user_id: '', role: 'toString' }
  ]

  it.each(OF_EACH)('leaves out the detail of %s', (action) => {
    for (const metadata of [...strange, ...nested]) {
      expect(detail(action, metadata), JSON.stringify(metadata)).toBeNull()
    }
  })

  it('leaves out a detail that is only partly there', () => {
    expect(detail('membership.role_changed', { user_id: HERE, to_role: 'admin' })).toBeNull()
    expect(detail('assignment.granted', { user_id: HERE, region_id: null })).toBeNull()
  })

  it('keeps the kind of record without its reason, and nothing for an unknown kind', () => {
    for (const reason of [null, '  ', 7, { a: 1 }]) {
      expect(detail('review.rejected', { reason })).toEqual({
        kind: 'record',
        record: 'prices',
        reason: null
      })
    }
    for (const entity_type of ['review', 'constructor']) {
      expect(detail('review.rejected', { reason: 'x' }, { entity_type })).toBeNull()
    }
  })
})

describe('automatic approval', () => {
  const change = (before: unknown, after: unknown) =>
    detail('tenant.auto_approval_changed', {
      before: { auto_approve_enabled: before },
      after: { auto_approve_enabled: after }
    })

  it('says on or off only when that changed', () => {
    expect(change(false, true)).toEqual({ kind: 'switched', on: true })
    expect(change(true, false)).toEqual({ kind: 'switched', on: false })
    expect(change(true, true)).toBeNull()
    expect(change(undefined, true)).toBeNull()
    expect(change('no', true)).toBeNull()
  })
})
