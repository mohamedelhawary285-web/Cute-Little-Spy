// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * Joining and coming back to the invitation (spec 002 T056, T058; R4, R5). The
 * whole journeys are in `e2e-prod/join.spec.ts`; here is what they cannot show:
 * answers that go wrong, and what stays in the browser.
 */

const browser = vi.hoisted(() => ({ jar: new Map<string, string>(), signedIn: false }))
const auth = vi.hoisted(() => ({ created_by: undefined as string | undefined, broken: false }))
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
      setSession: async (session: { access_token: string }) => {
        if (auth.broken) return { error: new Error('refused') }
        browser.jar.set('sb-session', session.access_token)
        return { error: null }
      },
      signOut: async () => ({ error: null }),
      updateUser: async () => ({
        data: { user: { app_metadata: { created_by: auth.created_by } } },
        error: null
      })
    }
  })
}))

import { confirmLink, setPassword, signIn, signOut, signOutToInvitation } from '../actions'
import { acceptInvitation, keepInvitation, lookAtInvitation } from '../invite'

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
  auth.broken = false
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

const PASSWORD = 'fresh-beans-2027'
const NEW = {
  name: ' Mona Adel ',
  email: ' mona@dune.example ',
  password: PASSWORD,
  confirm: PASSWORD
}
const body = () => new Request(...(send.mock.calls[0] as Parameters<typeof fetch>)).json()

describe('lookAtInvitation', () => {
  it.each([
    ['account_required', 'new'],
    ['sign_in_required', 'signIn']
  ])('%s leads to %s', async (outcome, step) => {
    // Somebody signed in since the page was drawn: still asked as nobody, or
    // opening the page could accept (FR-024).
    browser.signedIn = true
    answer(200, { outcome })
    expect(await lookAtInvitation()).toEqual({ step })
    const sent = new Request(...(send.mock.calls[0] as Parameters<typeof fetch>))
    expect(await sent.json()).toEqual({ token: 'secret' })
    expect(sent.headers.has('authorization')).toBe(false)
    expect(invited()).toBe('secret')
  })

  it('forgets a dead link, and keeps one it could not ask about', async () => {
    refuse(500, 'internal_error')
    expect(await lookAtInvitation()).toEqual({ problem: 'unavailable' })
    expect(invited()).toBe('secret')
    refuse(400, 'invitation_invalid')
    expect(await lookAtInvitation()).toEqual({ step: 'unusable' })
    expect(await lookAtInvitation()).toEqual({ step: 'noLink' })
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

  it('signs a new person in with the password they chose, in one step', async () => {
    const session = { access_token: 'a', refresh_token: 'b', user: { id: 'u' } }
    answer(200, { outcome: 'accepted', tenant_id: 't-9', role: 'viewer', session })
    await expect(acceptInvitation(form(NEW))).rejects.toThrow('to /enter?tenant=t-9')
    const sent = await body()
    expect(sent).toEqual({
      token: 'secret',
      full_name: 'Mona Adel',
      email: 'mona@dune.example',
      password: PASSWORD
    })
    expect([...browser.jar.keys()]).toEqual(['sb-session'])
  })

  it('has joined even when the browser cannot be signed in', async () => {
    auth.broken = true
    answer(200, { outcome: 'accepted', tenant_id: 't-9', session: { access_token: 'a' } })
    await expect(acceptInvitation(form(NEW))).rejects.toThrow('to /sign-in')
    expect(browser.jar.size).toBe(0)
  })

  it('sends no password for somebody who is signed in', async () => {
    browser.signedIn = true
    answer(200, { outcome: 'accepted', tenant_id: 't-9', role: 'viewer' })
    await expect(acceptInvitation(form(NEW))).rejects.toThrow('to /enter')
    expect(await body()).toEqual({ token: 'secret', full_name: 'Mona Adel' })
  })

  it('hands on what is wrong with the password or the address', async () => {
    refuse(422, 'password_refused')
    expect(await acceptInvitation(form(NEW))).toEqual({ step: 'new', problem: 'leaked' })
    refuse(422, 'invitation_email_mismatch')
    expect(await acceptInvitation(form(NEW))).toEqual({ step: 'new', problem: 'emailOther' })
    expect(invited()).toBe('secret')
  })

  it.each([
    [{ name: ' ' }, { problem: 'nameEmpty' }],
    [{ name: 'ن'.repeat(201) }, { problem: 'nameLong', length: 201 }],
    [{ email: '  ' }, { problem: 'emailEmpty' }],
    [{ confirm: '' }, { problem: 'mismatch' }],
    [{ confirm: 'fresh-beans-2028' }, { problem: 'mismatch' }],
    [{ password: '' }, { problem: 'passwordEmpty' }],
    [{ password: 'beans-1' }, { problem: 'short', length: 7 }],
    [{ password: 'fresh-beans' }, { problem: 'digit' }],
    [{ password: '1234567890' }, { problem: 'letter' }],
    [{ password: 'x1'.repeat(37) }, { problem: 'long' }],
    [{ password: `a1${'ن'.repeat(36)}` }, { problem: 'long' }]
  ])('refuses %j of a new person before asking anyone', async (wrong, expected) => {
    expect(await acceptInvitation(form({ ...NEW, ...wrong }))).toEqual({ step: 'new', ...expected })
    expect(send).not.toHaveBeenCalled()
  })

  it('asks a signed-in person again for an empty name', async () => {
    browser.signedIn = true
    expect(await acceptInvitation(form({ name: '' }))).toEqual({
      step: 'name',
      problem: 'nameEmpty'
    })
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
