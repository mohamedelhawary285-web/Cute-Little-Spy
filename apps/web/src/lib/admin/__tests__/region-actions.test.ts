// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * The region and assignment actions (spec 002 T076, T077; FR-035 to FR-038,
 * FR-041). Only the network and Next's own functions are replaced.
 */

const refresh = vi.hoisted(() => vi.fn())
const session = vi.hoisted(() => ({ tenant: 'team-1' as string | null, signedIn: true }))
vi.mock('server-only', () => ({}))
vi.mock('next/cache', () => ({ refresh }))
vi.mock('next/headers', () => ({ headers: async () => new Headers() }))
vi.mock('@/lib/auth/server', () => ({
  getServerApiContext: async () =>
    session.signedIn
      ? { getAccessToken: async () => 'token', getTenantId: () => session.tenant }
      : null
}))

import { assignRegion, withdrawRegion } from '../assignment-actions'
import { sendAgain } from '../invitation-actions'
import { deleteRegion, saveRegion } from '../region-actions'

const ID = 'a2f6f0a4-0000-4000-8000-000000000001'
const PARENT = 'a2f6f0a4-0000-4000-8000-000000000002'
let calls: Array<{ route: string; body: unknown }>
let answer: () => Response

const problem =
  (status: number, slug: string, more = {}) =>
  () =>
    Response.json({ type: `/problems/${slug}`, title: slug, status, ...more }, { status })
const form = (values: Record<string, string>) => {
  const data = new FormData()
  for (const [name, value] of Object.entries({ tenant: 'team-1', ...values })) data.set(name, value)
  return data
}
const NEW = { name_en: ' Riyadh ', name_ar: 'الرياض', parent_region_id: '', country: 'SA' }
const ASSIGN = { user_id: ID, region_id: PARENT, can_submit: 'yes' }

beforeEach(() => {
  calls = []
  refresh.mockReset()
  Object.assign(session, { tenant: 'team-1', signedIn: true })
  answer = () => Response.json({ id: ID })
  vi.stubGlobal('fetch', async (input: string, init: RequestInit) => {
    calls.push({
      route: `${init.method} ${new URL(input).pathname}`,
      body: init.body ? JSON.parse(String(init.body)) : null
    })
    return answer()
  })
})

describe('saving a region', () => {
  it('adds one, at the top when no place is chosen', async () => {
    expect(await saveRegion(form(NEW))).toEqual({ done: true })
    expect(calls).toEqual([
      { route: 'POST /regions', body: { ...NEW, name_en: 'Riyadh', parent_region_id: null } }
    ])
    expect(refresh).toHaveBeenCalledOnce()
  })
  it('sends only what the form has when it changes one', async () => {
    await saveRegion(form({ id: ID, parent_region_id: PARENT }))
    await saveRegion(form({ id: ID, parent_region_id: '' }))
    expect(calls).toEqual([
      { route: `PATCH /regions/${ID}`, body: { parent_region_id: PARENT } },
      { route: `PATCH /regions/${ID}`, body: { parent_region_id: null } }
    ])
  })
  it('asks the API nothing about a form that is wrong', async () => {
    expect(await saveRegion(form({ ...NEW, name_en: ' ', name_ar: '' }))).toEqual({
      problems: ['nameEn', 'nameAr']
    })
    for (const wrong of [
      { ...NEW, parent_region_id: 'x' },
      { ...NEW, country: 'Saudi' },
      { name_en: 'Riyadh' },
      { ...NEW, id: '../members' }
    ]) {
      expect(await saveRegion(form(wrong))).toEqual({ problems: ['failed'] })
    }
    expect(calls).toEqual([])
  })
  it.each([
    [422, 'region_hierarchy_invalid', { reason: 'cycle' }, 'cycle'],
    [422, 'region_hierarchy_invalid', { reason: 'depth_exceeded' }, 'depth'],
    [422, 'region_hierarchy_invalid', { reason: 'cross_tenant_parent' }, 'parentGone'],
    [409, 'conflict', {}, 'taken'],
    [404, 'not_found', {}, 'gone'],
    [403, 'forbidden', {}, 'forbidden'],
    [422, 'validation_failed', {}, 'failed'],
    [503, 'unavailable', {}, 'unknown']
  ])('explains %s %s %o', async (status, slug, more, expected) => {
    answer = problem(status, slug, more)
    expect(await saveRegion(form(NEW))).toEqual({ problems: [expected] })
    expect(refresh).toHaveBeenCalledOnce()
  })
})

describe('assigning', () => {
  it('sends one region for one person, and never a store', async () => {
    expect(await assignRegion(form({ ...ASSIGN, location_id: ID }))).toEqual({ done: true })
    await assignRegion(form({ ...ASSIGN, can_submit: 'no' }))
    const body = { user_id: ID, scope_type: 'region', region_id: PARENT, can_submit: true }
    expect(calls).toEqual([
      { route: 'POST /assignments', body },
      { route: 'POST /assignments', body: { ...body, can_submit: false } }
    ])
  })
  it('asks the API nothing about a form that is wrong', async () => {
    expect(await assignRegion(form({ ...ASSIGN, region_id: '' }))).toEqual({
      problems: ['region']
    })
    for (const wrong of [{ region_id: 'x' }, { user_id: 'x' }, { can_submit: '' }]) {
      expect(await assignRegion(form({ ...ASSIGN, ...wrong }))).toEqual({ problems: ['failed'] })
    }
    expect(calls).toEqual([])
  })
  it.each([
    [422, 'assignment_role_invalid', 'role'],
    [409, 'conflict', 'already'],
    [422, 'cross_tenant_reference', 'regionGone'],
    [403, 'forbidden', 'forbidden'],
    [500, 'internal_error', 'unknown']
  ])('explains %s %s', async (status, slug, expected) => {
    answer = problem(status, slug)
    expect(await assignRegion(form(ASSIGN))).toEqual({ problems: [expected] })
    expect(refresh).toHaveBeenCalledOnce()
  })
})

describe.each([
  ['deleting a region', deleteRegion, `DELETE /regions/${ID}`, 'unknownDelete'],
  ['withdrawing', withdrawRegion, `DELETE /assignments/${ID}`, 'unknownWithdraw']
])('%s', (_name, action, route, unknown) => {
  it('names the row, and never says that a lost answer failed', async () => {
    answer = () => new Response(null, { status: 204 })
    expect(await action(form({ id: ID }))).toEqual({ done: true })
    answer = () => {
      throw new TypeError('fetch failed')
    }
    expect(await action(form({ id: ID }))).toEqual({ problems: [unknown] })
    expect(calls.map((call) => call.route)).toEqual([route, route])
    expect(refresh).toHaveBeenCalledTimes(2)
  })
  it('changes nothing for a wrong id, another team or nobody', async () => {
    expect(await action(form({ id: '../members' }))).toEqual({ problems: ['failed'] })
    session.tenant = 'team-2'
    expect(await action(form({ id: ID }))).toEqual({ problems: ['teamChanged'] })
    session.signedIn = false
    expect(await action(form({ id: ID }))).toEqual({ problems: ['signedOut'] })
    expect(calls).toEqual([])
    expect(refresh).not.toHaveBeenCalled()
  })
})

it('says a region in use cannot be deleted', async () => {
  answer = problem(409, 'region_in_use')
  expect(await deleteRegion(form({ id: ID }))).toEqual({ problems: ['inUse'] })
})

it('counts the planned regions that sending again left out', async () => {
  answer = () => Response.json({ id: ID, pending_assignments: [{ region_id: PARENT }] })
  expect(await sendAgain(form({ id: ID, planned: '3' }))).toEqual({ done: true, dropped: 2 })
  expect(await sendAgain(form({ id: ID, planned: '1' }))).toEqual({ done: true })
})
