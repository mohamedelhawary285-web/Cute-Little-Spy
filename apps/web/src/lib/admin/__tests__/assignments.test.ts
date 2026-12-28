import type { AssignmentOut, Member, RegionOut } from '@cute-little-spy/api-client'
import { describe, expect, it } from 'vitest'

import { assignmentsHref, readView, toCoverage } from '../assignments'
import { readInvite } from '../invitations'
import { buildTree } from '../region-tree'

const region = (id: string, parent: string | null = null) =>
  ({ id, name_en: id, name_ar: `${id} ع`, parent_region_id: parent, country: 'SA' }) as RegionOut
const member = (id: string, full_name: string | null, role = 'field_supervisor') =>
  ({ user_id: id, full_name, email: `${id}@dune.example`, role }) as Member
const held = (user_id: string, region_id: string, revoked_at: string | null = null) =>
  ({
    id: `${user_id}-${region_id}`,
    user_id,
    scope_type: 'region',
    region_id,
    region_name_en: region_id,
    region_name_ar: `${region_id} ع`,
    can_submit: true,
    // Late in the evening in London is the next day in Riyadh.
    created_at: '2026-12-01T22:30:00Z',
    revoked_at
  }) as AssignmentOut

const rows = buildTree([region('north'), region('riyadh', 'north'), region('west')], 'en')
const members = [
  member('khalid', 'Khalid'),
  member('amal', null),
  member('zed', 'Zed'),
  member('noura', 'Noura', 'owner')
]
const viewer = { locale: 'en', timezone: 'Asia/Riyadh' }
const cover = (assignments: AssignmentOut[], as = viewer) =>
  toCoverage({ members, assignments, rows }, as)

describe('who covers what', () => {
  it('puts who has nothing first, and lists Field Supervisors only', () => {
    const { people } = cover([held('khalid', 'west'), held('khalid', 'north')])
    expect(people.map((person) => person.id)).toEqual(['amal', 'zed', 'khalid'])
    expect(people[2]!.held.map((one) => one.region)).toEqual(['north', 'west'])
    expect(people[2]!.held[0]!.since).toBe('2 Dec 2026')
  })
  it('names every supervisor of a region (D77)', () => {
    const { regions } = cover([held('zed', 'west'), held('khalid', 'west'), held('amal', 'west')])
    expect(regions).toHaveLength(1)
    expect(regions[0]!.held.map((one) => one.person)).toEqual([
      'amal@dune.example',
      'Khalid',
      'Zed'
    ])
  })
  it('counts a region as covered through the one above, and not once withdrawn', () => {
    const both = [held('khalid', 'north'), held('zed', 'west')]
    expect(cover(both).allCovered).toBe(true)
    expect(cover(both.slice(0, 1)).allCovered).toBe(false)
    expect(cover([both[0]!, held('zed', 'west', '2026-12-05T09:00:00Z')]).allCovered).toBe(false)
    expect(toCoverage({ members, assignments: [], rows: [] }, viewer).allCovered).toBe(false)
  })
  it('keeps what was withdrawn, the latest first, and who left', () => {
    const { withdrawn, people } = cover([
      held('khalid', 'west', '2026-12-05T09:00:00Z'),
      held('gone', 'north', '2026-12-09T09:00:00Z')
    ])
    expect(withdrawn).toMatchObject([
      { person: null, former: true, region: 'north', until: '9 Dec 2026' },
      { person: 'Khalid', former: false, region: 'west' }
    ])
    expect(people.every((person) => person.held.length === 0)).toBe(true)
  })
  it('is in the language of the page', () => {
    const { people } = cover([held('khalid', 'west')], { ...viewer, locale: 'ar' })
    expect(people.at(-1)!.held[0]).toMatchObject({ region: 'west ع', since: '2 ديسمبر 2026' })
  })
})

describe('the address of a view', () => {
  it('is read and written the same way', () => {
    expect(readView('regions')).toBe('regions')
    expect(readView(['regions'])).toBe('people')
    expect(readView('else')).toBe('people')
    expect(assignmentsHref('people')).toBe('/app/admin/assignments')
    expect(assignmentsHref('withdrawn', 2)).toBe('/app/admin/assignments?view=withdrawn&pages=2')
  })
})

describe('the regions of an invitation (FR-018)', () => {
  const ID = 'a2f6f0a4-0000-4000-8000-000000000001'
  const read = (role: string, regions: string) => {
    const form = new FormData()
    for (const [name, value] of Object.entries({
      email: 'omar@dune.example',
      role,
      locale: 'en',
      regions
    }))
      form.set(name, value)
    return readInvite(form)
  }
  const chosen = JSON.stringify([{ region_id: ID, can_submit: false }])
  it('go with a Field Supervisor only', () => {
    expect(read('field_supervisor', chosen)).toMatchObject({
      body: { pending_assignments: [{ scope_type: 'region', region_id: ID, can_submit: false }] }
    })
    const viewerBody = read('viewer', chosen)
    expect('body' in viewerBody && 'pending_assignments' in viewerBody.body).toBe(false)
  })
  it('are refused when they are not regions', () => {
    for (const wrong of ['{', '{}', '[1]', '[null]', '[{"region_id":"x","can_submit":true}]']) {
      expect(read('field_supervisor', wrong)).toEqual({ problems: ['failed'] })
    }
  })
})
