// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * Switching between teams (spec 002 T080; R12, FR-040). The real `/me` reading
 * and the real choice run here; only the cookies, the session and the network
 * are replaced. The remembered team never decides anything: `/me` does.
 */

const browser = vi.hoisted(() => ({ jar: new Map<string, string>(), signedIn: true }))
const refresh = vi.hoisted(() => vi.fn())
vi.mock('server-only', () => ({}))
vi.mock('next/cache', () => ({ refresh }))
vi.mock('next/headers', () => ({
  headers: async () => new Headers(),
  cookies: async () => ({
    getAll: () => [...browser.jar].map(([name, value]) => ({ name, value })),
    get: (name: string) =>
      browser.jar.has(name) ? { name, value: browser.jar.get(name)! } : undefined,
    set: (name: string, value: string) => browser.jar.set(name, value)
  })
}))
vi.mock('next-intl/server', () => ({ getLocale: async () => 'ar' }))
vi.mock('@/lib/auth/server', () => ({
  getServerApiContext: async () =>
    browser.signedIn
      ? {
          getAccessToken: async () => 'token',
          getTenantId: () => browser.jar.get('active-tenant') ?? null
        }
      : null
}))

import { getAccess } from '@/lib/records/server'

import { switchTenant } from '../tenant'

const ACME = 'a0000000-0000-4000-8000-000000000001'
const DUNE = 'd0000000-0000-4000-8000-000000000002'
const LEFT = 'c0000000-0000-4000-8000-000000000003'

const member = (tenant_id: string, role: string, tenant_status = 'active') => ({
  tenant_id,
  tenant_name: tenant_id.slice(0, 4),
  tenant_slug: tenant_id.slice(0, 4),
  tenant_status,
  role
})
let memberships: ReturnType<typeof member>[]
const send = vi.fn<typeof fetch>()

beforeEach(() => {
  browser.jar = new Map()
  browser.jar.set('active-tenant', ACME)
  browser.signedIn = true
  memberships = [member(ACME, 'owner'), member(DUNE, 'viewer')]
  refresh.mockReset()
  send
    .mockReset()
    .mockImplementation(async () => Response.json({ user_id: 'u', full_name: 'Sara', memberships }))
  vi.stubGlobal('fetch', send)
})

const to = (tenant?: string) => {
  const form = new FormData()
  if (tenant !== undefined) form.set('to', tenant)
  return switchTenant(form)
}
const remembered = () => browser.jar.get('active-tenant')

describe('switchTenant', () => {
  it('remembers the team and names its first page', async () => {
    expect(await to(DUNE)).toEqual({ path: '/ar/app' })
    expect(remembered()).toBe(DUNE)
  })

  it('opens "My area" where the person is a Field Supervisor', async () => {
    memberships = [member(ACME, 'owner'), member(DUNE, 'field_supervisor')]
    expect(await to(DUNE)).toEqual({ path: '/ar/app/my-area' })
  })

  it('asks for the memberships again at every switch', async () => {
    await to(DUNE)
    memberships = [member(DUNE, 'viewer')]
    expect(await to(ACME)).toEqual({ problem: 'gone' })
    expect(remembered()).toBe(DUNE)
    expect(send).toHaveBeenCalledTimes(2)
  })

  it.each([
    ['a team the person left', LEFT],
    ['no team', undefined],
    ['something that is no team', '../app']
  ])('stays for %s, and shows the teams as they are now', async (_, tenant) => {
    expect(await to(tenant)).toEqual({ problem: 'gone' })
    expect(remembered()).toBe(ACME)
    expect(refresh).toHaveBeenCalled()
  })

  it('stays for a suspended team', async () => {
    memberships = [member(ACME, 'owner'), member(DUNE, 'viewer', 'suspended')]
    expect(await to(DUNE)).toEqual({ problem: 'suspended' })
    expect(remembered()).toBe(ACME)
    expect(refresh).toHaveBeenCalled()
  })

  it('gives nothing to a cookie changed by hand', async () => {
    browser.jar.set('active-tenant', LEFT)
    expect(await to(LEFT)).toEqual({ problem: 'gone' })
    // A team of their own can still be chosen from there.
    expect(await to(DUNE)).toEqual({ path: '/ar/app' })
    expect(remembered()).toBe(DUNE)
  })

  it('stays when the memberships cannot be read', async () => {
    send.mockImplementation(async () => new Response(null, { status: 503 }))
    expect(await to(DUNE)).toEqual({ problem: 'failed' })
    send.mockRejectedValue(new TypeError('fetch failed'))
    expect(await to(DUNE)).toEqual({ problem: 'failed' })
    expect(remembered()).toBe(ACME)
  })

  it('sends a person whose session ended to sign in', async () => {
    browser.signedIn = false
    expect(await to(DUNE)).toEqual({ path: '/ar/sign-in' })
    expect(remembered()).toBe(ACME)
    expect(send).not.toHaveBeenCalled()
  })
})

describe('the teams a page is given', () => {
  it('are every team, and say whether the one on screen is usable', async () => {
    memberships = [member(ACME, 'owner', 'suspended'), member(DUNE, 'viewer')]
    const access = await getAccess()
    expect(access.teams.map((team) => team.tenant_id)).toEqual([ACME, DUNE])
    expect(access.usableTenant).toBe(false)
  })

  it('are unknown, not none, when the answer holds no list', async () => {
    send.mockImplementation(async () => Response.json({ user_id: 'u' }))
    expect(await getAccess()).toMatchObject({ teams: [], usableTenant: null })
  })
})
