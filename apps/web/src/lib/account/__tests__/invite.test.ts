// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * Joining and coming back to the invitation (spec 002 T056, T058; R4, R5). The
 * whole journeys are in `e2e-prod/join.spec.ts`; here is what they cannot show:
 * answers that go wrong, and what stays in the browser.
 */

const browser = vi.hoisted(() => ({ jar: new Map<string, string>(), signedIn: false }))
const auth = vi.hoisted(() => ({ created_by: undefined as string | undefined }))
vi.mock('server-only', () => ({}))
vi.mock('next/headers', () => ({
  headers: async () => new Headers(),
  cookies: async () => ({
    getAll: () => [...browser.jar].map(([name, value]) => ({ name, value })),
    get: (name: string) =>
      browser.jar.has(name) ? { name, value: browser.jar.get(name)! } : undefined,
    set: (name: string, value: string, options?: { maxAge?: number }) => {
      if (!value || options?.maxAge === 0) browser.jar.delete(name)
      else browser.jar.set(name, value)
    },
    delete: (name: string) => browser.jar.delete(name)
  })
}))
vi.mock('next-intl/server', () => ({ getLocale: async () => 'en' }))
vi.mock('@/i18n/navigation', () => ({
  redirect: ({ href }: { href: string }) => {
    throw new Error(`to ${href}`)
  }
}))
vi.mock('@/lib/auth/server', () => ({
  getServerApiContext: async () =>
    browser.signedIn ? { getAccessToken: async () => 'token', getTenantId: () => 'other' } : null
}))
vi.mock('@supabase/ssr', () => ({
  createServerClient: () => ({
    auth: {
      setSession: async () => ({ error: null }),
      signOut: async () => ({ error: null }),
      updateUser: async () => ({
        data: { user: { app_metadata: { created_by: auth.created_by } } },
        error: null
      })
    }
  })
}))

import { confirmLink, setPassword, signIn, signOut, signOutToInvitation } from '../actions'
import { acceptInvitation, keepInvitation } from '../invite'

const emptyJar = () => [...browser.jar.keys()].forEach((name) => browser.jar.delete(name))
const send = vi.fn<typeof fetch>()
const answer = (status: number, body: object, headers?: HeadersInit) =>
  send.mockImplementation(async () => Response.json(body, { status, headers }))
const refuse = (status: number, slug: string, headers?: HeadersInit) =>
  answer(status, { type: `/problems/${slug}`, title: slug, status }, headers)
const form = (values: Record<string, string> = {}) => {
  const data = new FormData()
  for (const [name, value] of Object.entries(values)) data.set(name, value)
  return data
}
const invited = () => browser.jar.get('invite')

beforeEach(() => {
  emptyJar()
  browser.jar.set('invite', 'secret')
  browser.signedIn = false
  auth.created_by = undefined
  vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', 'http://auth.test')
  vi.stubEnv('NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY', 'publishable')
  send.mockReset()
  vi.stubGlobal('fetch', send)
})

describe('keepInvitation', () => {
  it('replaces the link that was opened before', async () => {
    expect(await keepInvitation('newer_-1')).toBe(true)
    expect(invited()).toBe('newer_-1')
  })
  it.each(['', 'a'.repeat(513), 'a b', 'a;b=c', 'a\u0000'])('keeps no %j', async (token) => {
    expect(await keepInvitation(token)).toBe(false)
    expect(invited()).toBe('secret')
  })
})

describe('acceptInvitation', () => {
  it('sends the secret and no team, and goes to the team that was joined', async () => {
    browser.signedIn = true
    answer(200, { outcome: 'accepted', tenant_id: 't-9', role: 'viewer' })
    await expect(acceptInvitation(form({ name: ' Mona Adel ' }))).rejects.toThrow(
      'to /enter?tenant=t-9'
    )
    const sent = new Request(...(send.mock.calls[0] as Parameters<typeof fetch>))
    expect(await sent.json()).toEqual({ token: 'secret', full_name: 'Mona Adel' })
    expect(sent.headers.get('authorization')).toBe('Bearer token')
    expect(sent.headers.has('x-tenant-id')).toBe(false)
    expect(invited()).toBeUndefined()
  })

  it.each([
    ['password_setup_sent', 'email'],
    ['sign_in_required', 'signIn']
  ])('after %s the next step is %s', async (outcome, step) => {
    answer(200, { outcome, tenant_id: null, role: null })
    expect(await acceptInvitation(form())).toEqual({ step })
    expect(invited()).toBe('secret')
  })

  it.each([
    ['', { step: 'name', problem: 'nameEmpty' }],
    ['   ', { step: 'name', problem: 'nameEmpty' }],
    ['ن'.repeat(201), { step: 'name', problem: 'nameLong', length: 201 }]
  ])('refuses the name %j before asking anyone', async (name, expected) => {
    expect(await acceptInvitation(form({ name }))).toEqual(expected)
    expect(send).not.toHaveBeenCalled()
  })

  it('without a link asks for it', async () => {
    emptyJar()
    expect(await acceptInvitation(form())).toEqual({ step: 'noLink' })
    expect(send).not.toHaveBeenCalled()
  })

  it('forgets a dead link, but not while someone else is signed in', async () => {
    refuse(400, 'invitation_invalid')
    browser.signedIn = true
    expect(await acceptInvitation(form())).toEqual({ step: 'unusable' })
    expect(invited()).toBe('secret')
    browser.signedIn = false
    expect(await acceptInvitation(form())).toEqual({ step: 'unusable' })
    expect(invited()).toBeUndefined()
  })

  it('keeps the link when nobody can tell what happened', async () => {
    refuse(500, 'internal_error')
    expect(await acceptInvitation(form())).toEqual({ problem: 'unavailable' })
    send.mockRejectedValue(new TypeError('fetch failed'))
    expect(await acceptInvitation(form())).toEqual({ problem: 'unavailable' })
    refuse(429, 'rate_limited', { 'retry-after': '600' })
    const limited = await acceptInvitation(form())
    expect(limited.problem).toBe('tooMany')
    expect((Date.parse(limited.retryAt!) - Date.now()) / 1000).toBeCloseTo(600, -1)
    expect(invited()).toBe('secret')
  })
})

describe('coming back to the invitation', () => {
  const RIGHT = { email: 'sara@dune.example', password: 'coffee-2026-beans' }
  const session = { access_token: 'a', refresh_token: 'b' }

  it('signing in goes back only when asked to, in the same language', async () => {
    answer(200, session)
    const to = (next?: string) => signIn(form({ ...RIGHT, ...(next ? { next } : {}) }))
    await expect(to('/en/invite/accept')).rejects.toThrow('to /invite/accept')
    await expect(to()).rejects.toThrow(/to \/enter$/)
    await expect(to('/ar/invite/accept')).rejects.toThrow(/to \/enter$/)
    await expect(to('//evil.example/en/invite/accept')).rejects.toThrow(/to \/enter$/)
  })

  it('an email link goes back while the browser holds the invitation', async () => {
    answer(200, session)
    const use = () => confirmLink(form({ token_hash: 'a', type: 'email' }))
    await expect(use()).rejects.toThrow('to /invite/accept')
    emptyJar()
    await expect(use()).rejects.toThrow(/to \/enter$/)
  })

  it('a chosen password goes back with the invitation, or for an account made for one', async () => {
    const choose = () => {
      browser.jar.set('sb-session', 'x')
      return setPassword(form({ password: 'fresh-beans-2027' }))
    }
    await expect(choose()).rejects.toThrow('to /invite/accept')
    emptyJar()
    await expect(choose()).rejects.toThrow(/to \/enter$/)
    auth.created_by = 'invitation'
    await expect(choose()).rejects.toThrow('to /invite/accept')
  })

  it('only signing out on the invitation page keeps the invitation', async () => {
    browser.jar.set('sb-session', 'x')
    browser.jar.set('active-tenant', 't')
    await expect(signOutToInvitation()).rejects.toThrow('to /invite/accept')
    // The team used last is remembered on this device (US6 scenario 3).
    expect([...browser.jar.keys()].sort()).toEqual(['active-tenant', 'invite'])
    await expect(signOut()).rejects.toThrow('to /sign-in')
    expect([...browser.jar.keys()]).toEqual(['active-tenant'])
  })
})
