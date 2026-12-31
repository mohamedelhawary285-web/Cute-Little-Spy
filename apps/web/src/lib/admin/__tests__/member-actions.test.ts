// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * The member actions (spec 002 T072; FR-032, FR-033). Only the network and
 * Next's own functions are replaced.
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

import { changeMemberRole, removeMember, transferOwnership } from '../member-actions'

const ID = 'a2f6f0a4-0000-4000-8000-000000000001'
type Call = { method: string; path: string; tenant: string | null; body: unknown }
let calls: Call[]
let answers: Record<string, () => Response>

const problem = (status: number, slug: string) => () =>
  Response.json({ type: `/problems/${slug}`, title: slug, status }, { status })
const form = (values: Record<string, string>) => {
  const data = new FormData()
  for (const [name, value] of Object.entries({
    tenant: 'team-1',
    id: ID,
    from: 'analyst',
    ...values
  }))
    data.set(name, value)
  return data
}

beforeEach(() => {
  calls = []
  refresh.mockReset()
  Object.assign(session, { tenant: 'team-1', signedIn: true })
  answers = {
    [`PATCH /members/${ID}`]: () => Response.json({ user_id: ID, role: 'viewer' }),
    [`DELETE /members/${ID}`]: () => new Response(null, { status: 204 })
  }
  vi.stubGlobal('fetch', async (input: string, init: RequestInit) => {
    const { pathname, search } = new URL(input)
    calls.push({
      method: init.method!,
      path: pathname + search,
      tenant: new Headers(init.headers).get('x-tenant-id'),
      body: init.body ? JSON.parse(String(init.body)) : null
    })
    const answer = answers[`${init.method} ${pathname}`]
    if (!answer) throw new TypeError('fetch failed')
    return answer()
  })
})

describe('changing a role', () => {
  it('names the member and the role, to the open team, and refreshes', async () => {
    expect(await changeMemberRole(form({ role: 'viewer' }))).toEqual({ done: true })
    expect(calls).toEqual([
      {
        method: 'PATCH',
        path: `/members/${ID}`,
        tenant: 'team-1',
        body: { role: 'viewer', expected_role: 'analyst' }
      }
    ])
    expect(refresh).toHaveBeenCalledOnce()
  })
  it('asks the API nothing about a form with no role', async () => {
    expect(await changeMemberRole(form({}))).toEqual({ problems: ['role'] })
    expect(calls).toEqual([])
    expect(refresh).not.toHaveBeenCalled()
  })
})

describe.each([
  ['changing a role', changeMemberRole, `PATCH /members/${ID}`, () => form({ role: 'viewer' })],
  ['removing', removeMember, `DELETE /members/${ID}`, () => form({})]
])('%s', (_name, action, route, make) => {
  it('names the member and gives no address back', async () => {
    expect(await action(make())).toEqual({ done: true })
    expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual([
      route.startsWith('DELETE') ? `${route}?expected_role=analyst` : route
    ])
    expect(refresh).toHaveBeenCalledOnce()
  })
  it.each([
    ['id', '../members'],
    ['from', 'nobody']
  ])('refuses a wrong %s', async (field, value) => {
    const bad = make()
    bad.set(field, value)
    expect(await action(bad)).toEqual({ problems: ['failed'] })
    expect(calls).toEqual([])
  })
  it('changes nothing when the team was switched since', async () => {
    session.tenant = 'team-2'
    expect(await action(make())).toEqual({ problems: ['teamChanged'] })
    session.tenant = null
    expect(await action(make())).toEqual({ problems: ['teamChanged'] })
    session.signedIn = false
    expect(await action(make())).toEqual({ problems: ['signedOut'] })
    expect(calls).toEqual([])
    expect(refresh).not.toHaveBeenCalled()
  })
  it('refreshes before saying why a refusal happened', async () => {
    answers[route] = problem(409, 'last_owner_protected')
    expect(await action(make())).toEqual({ problems: ['lastOwner'] })
    expect(refresh).toHaveBeenCalledOnce()
  })
  it('never says that a lost answer failed', async () => {
    delete answers[route]
    const answer = await action(make())
    expect(answer).toEqual({
      problems: [route.startsWith('DELETE') ? 'unknownRemove' : 'unknown']
    })
    expect(refresh).toHaveBeenCalledOnce()
  })
})

describe('handing over ownership', () => {
  const route = 'POST /members/transfer-ownership'
  beforeEach(() => {
    answers[route] = () => new Response(null, { status: 204 })
  })
  it('names the new Owner to the open team, and refreshes', async () => {
    expect(await transferOwnership(form({}))).toEqual({ done: true })
    expect(calls).toEqual([
      {
        method: 'POST',
        path: '/members/transfer-ownership',
        tenant: 'team-1',
        body: { to_user_id: ID }
      }
    ])
    expect(refresh).toHaveBeenCalledOnce()
  })
  it('asks the API nothing without a member', async () => {
    expect(await transferOwnership(form({ id: '' }))).toEqual({ problems: ['newOwner'] })
    expect(calls).toEqual([])
  })
  it('hands nothing over when the team was switched since', async () => {
    session.tenant = 'team-2'
    expect(await transferOwnership(form({}))).toEqual({ problems: ['teamChanged'] })
    expect(calls).toEqual([])
  })
  it.each([
    [403, 'forbidden', 'forbidden'],
    [404, 'not_found', 'gone'],
    [500, 'internal_error', 'unknownTransfer']
  ])('explains a %i', async (status, slug, said) => {
    answers[route] = problem(status, slug)
    expect(await transferOwnership(form({}))).toEqual({ problems: [said] })
    expect(refresh).toHaveBeenCalledOnce()
  })
  it('never says that a lost answer failed', async () => {
    delete answers[route]
    expect(await transferOwnership(form({}))).toEqual({ problems: ['unknownTransfer'] })
  })
})
