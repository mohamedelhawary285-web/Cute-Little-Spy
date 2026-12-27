// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * The invitation actions (spec 002 T047; FR-014, FR-019, FR-022, FR-041). Only
 * the network and Next's own functions are replaced.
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

import { invite, revoke, sendAgain } from '../invitation-actions'

const ID = 'a2f6f0a4-0000-4000-8000-000000000001'
type Call = { method: string; path: string; tenant: string | null; body: unknown }
let calls: Call[]
let answers: Record<string, () => Response>

const problem = (status: number, slug: string, headers?: HeadersInit) => () =>
  Response.json({ type: `/problems/${slug}`, title: slug, status }, { status, headers })
const form = (values: Record<string, string>) => {
  const data = new FormData()
  for (const [name, value] of Object.entries({ tenant: 'team-1', ...values })) data.set(name, value)
  return data
}
const INVITE = { email: 'omar@dune.example', role: 'viewer', locale: 'ar' }

beforeEach(() => {
  calls = []
  refresh.mockReset()
  Object.assign(session, { tenant: 'team-1', signedIn: true })
  answers = {
    'POST /invitations': () => Response.json({ id: ID, email: 'omar@dune.example' }),
    [`POST /invitations/${ID}/resend`]: () => Response.json({ id: ID, email: 'omar@dune.example' }),
    [`DELETE /invitations/${ID}`]: () => new Response(null, { status: 204 })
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

describe('inviting', () => {
  it('sends the three fields to the open team and refreshes the page', async () => {
    expect(await invite(form(INVITE))).toEqual({ done: true })
    expect(calls).toEqual([
      { method: 'POST', path: '/invitations', tenant: 'team-1', body: INVITE }
    ])
    expect(refresh).toHaveBeenCalledOnce()
  })
  it('asks the API nothing about a form that is wrong', async () => {
    expect(await invite(form({ email: 'omar@dune' }))).toEqual({ problems: ['address', 'role'] })
    expect(calls).toEqual([])
  })
  it('passes on when the next email can go', async () => {
    answers['POST /invitations'] = problem(429, 'rate_limited', { 'retry-after': '1440' })
    const answer = await invite(form(INVITE))
    if (!('retryAt' in answer)) throw new Error('no time')
    const wait = Date.parse(answer.retryAt!) - Date.now()
    expect(Math.abs(wait - 1440_000)).toBeLessThan(5000)
    expect(refresh).not.toHaveBeenCalled()
  })
  it('shows the list again when the answer was lost', async () => {
    delete answers['POST /invitations']
    expect(await invite(form(INVITE))).toEqual({ problems: ['unknown'] })
    expect(refresh).toHaveBeenCalledOnce()
  })
})

describe.each([
  ['sending again', sendAgain, `POST /invitations/${ID}/resend`],
  ['revoking', revoke, `DELETE /invitations/${ID}`]
])('%s', (_name, action, route) => {
  it('names the invitation and gives no address back', async () => {
    expect(await action(form({ id: ID }))).toEqual({ done: true })
    expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual([route])
    expect(refresh).toHaveBeenCalledOnce()
  })
  it('refuses an id that is not one', async () => {
    expect(await action(form({ id: '../members' }))).toEqual({ problems: ['failed'] })
    expect(calls).toEqual([])
  })
  it('changes nothing when the team was switched since', async () => {
    session.tenant = 'team-2'
    expect(await action(form({ id: ID }))).toEqual({ problems: ['teamChanged'] })
    session.tenant = null
    expect(await action(form({ id: ID }))).toEqual({ problems: ['teamChanged'] })
    session.signedIn = false
    expect(await action(form({ id: ID }))).toEqual({ problems: ['signedOut'] })
    expect(calls).toEqual([])
    expect(refresh).not.toHaveBeenCalled()
  })
  it('finds out what somebody faster did, on whichever page it is', async () => {
    answers[route] = problem(409, 'conflict')
    const pages = [
      { items: [{ id: 'other', status: 'pending' }], next_cursor: 'c1' },
      { items: [{ id: ID, status: 'expired', email: 'omar@dune.example' }], next_cursor: null }
    ]
    answers['GET /invitations'] = () => Response.json(pages.shift())
    expect(await action(form({ id: ID }))).toEqual({ problems: ['conflict'], status: 'expired' })
    expect(calls.at(-1)!.path).toBe('/invitations?limit=200&cursor=c1')
    expect(refresh).toHaveBeenCalledOnce()
  })
  it('still says that it was refused when the list cannot be read', async () => {
    answers[route] = problem(409, 'conflict')
    expect(await action(form({ id: ID }))).toEqual({ problems: ['conflict'], status: null })
  })
})
