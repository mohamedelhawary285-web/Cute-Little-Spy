// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * The account actions (spec 002 T013; R1, R3, R11; FR-006 to FR-011).
 *
 * Only the network, the cookie store and the redirect are replaced. The real
 * Supabase library writes and clears the session cookies, so these tests see
 * what a browser would receive and not which function was called.
 */

const jar = vi.hoisted(() => new Map<string, string>())
vi.mock('server-only', () => ({}))
vi.mock('next/headers', () => ({
  headers: async () => new Headers({ 'x-edge-client-ip': '203.0.113.7' }),
  cookies: async () => ({
    getAll: () => [...jar].map(([name, value]) => ({ name, value })),
    get: (name: string) => (jar.has(name) ? { name, value: jar.get(name)! } : undefined),
    set: (name: string, value: string, options?: { maxAge?: number }) => {
      if (!value || options?.maxAge === 0) jar.delete(name)
      else jar.set(name, value)
    },
    delete: (name: string) => jar.delete(name)
  })
}))
vi.mock('next-intl/server', () => ({ getLocale: async () => 'en' }))
vi.mock('@/i18n/navigation', () => ({
  redirect: ({ href }: { href: string }) => {
    throw new Redirected(href)
  }
}))

import { confirmLink, requestLink, setPassword, signIn, signOut } from '../actions'

class Redirected extends Error {
  constructor(readonly href: string) {
    super(`redirected to ${href}`)
  }
}

const API = 'http://api.test'
const AUTH = 'http://auth.test'
const USER = { id: 'a2f6f0a4-0000-4000-8000-000000000001', email: 'sara@dune.example' }

const part = (value: object) => Buffer.from(JSON.stringify(value)).toString('base64url')
const TOKEN = [
  part({ alg: 'ES256', typ: 'JWT' }),
  part({ sub: USER.id, aal: 'aal1', exp: Math.floor(Date.now() / 1000) + 3600 }),
  'c2ln'
].join('.')
const SESSION = {
  access_token: TOKEN,
  refresh_token: 'refresh-1',
  expires_in: 3600,
  token_type: 'bearer',
  user: { id: USER.id }
}

type Call = { method: string; url: URL; body: Record<string, unknown>; headers: Headers }
type Answer = () => Response
let calls: Call[]
let answers: Record<string, Answer>

const problem = (status: number, slug: string, headers?: HeadersInit): Answer => {
  return () =>
    new Response(JSON.stringify({ type: `/problems/${slug}`, title: slug, status }), {
      status,
      headers: { 'content-type': 'application/problem+json', ...headers }
    })
}
const down: Answer = () => {
  throw new TypeError('fetch failed')
}
const made = (method: string, path: string) =>
  calls.filter((c) => c.method === method && c.url.pathname === path)

const form = (values: Record<string, string>) => {
  const data = new FormData()
  for (const [name, value] of Object.entries(values)) data.set(name, value)
  return data
}
/** Where the action sent the person, or a failure that shows what it answered. */
async function target(action: Promise<unknown>): Promise<URL> {
  try {
    const state = await action
    throw new Error(`no redirect; the form was told ${JSON.stringify(state)}`)
  } catch (cause) {
    if (cause instanceof Redirected) return new URL(cause.href, 'http://web.test')
    throw cause
  }
}
const emptyJar = () => [...jar.keys()].forEach((name) => jar.delete(name))
const sessionCookies = () => [...jar.keys()].filter((name) => name.startsWith('sb-'))

beforeEach(() => {
  vi.restoreAllMocks()
  emptyJar()
  calls = []
  vi.stubEnv('API_BASE_URL', API)
  vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', AUTH)
  vi.stubEnv('NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY', 'publishable')
  vi.stubEnv('CLIENT_ADDRESS_HEADER', 'X-Edge-Client-Ip')
  vi.stubEnv('WEB_PROXY_SECRET', 'shared')
  answers = {
    'POST /auth/sign-in': () => Response.json(SESSION),
    'POST /auth/confirm': () => Response.json(SESSION),
    'POST /auth/magic-link': () => new Response(null, { status: 204 }),
    'POST /auth/password-reset': () => new Response(null, { status: 204 }),
    'GET /auth/v1/user': () => Response.json(USER),
    'PUT /auth/v1/user': () => Response.json(USER),
    'POST /auth/v1/logout': () => new Response(null, { status: 204 })
  }
  vi.stubGlobal('fetch', async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = new Request(input, init)
    const url = new URL(request.url)
    const raw = await request.text()
    calls.push({
      method: request.method,
      url,
      body: raw ? JSON.parse(raw) : {},
      headers: request.headers
    })
    const answer = answers[`${request.method} ${url.pathname}`]
    if (!answer) throw new Error(`unexpected request: ${request.method} ${url}`)
    return answer()
  })
})

const RIGHT = { email: 'sara@dune.example', password: 'coffee-2026-beans' }

describe('signIn', () => {
  it('signs in through the API, never at Supabase directly (D48)', async () => {
    const to = await target(signIn(form(RIGHT)))
    expect(to.pathname).toBe('/enter')
    expect(sessionCookies()).not.toHaveLength(0)

    const [call] = made('POST', '/auth/sign-in')
    expect(call!.url.origin).toBe(API)
    expect(call!.body).toEqual(RIGHT)
    // Without these every visitor would share one limit (R2).
    expect(call!.headers.get('x-client-address')).toBe('203.0.113.7')
    expect(call!.headers.get('x-web-proxy-secret')).toBe('shared')
    expect(made('POST', '/auth/v1/token')).toHaveLength(0)
  })

  it('says the same for a wrong password and an unknown address', async () => {
    answers['POST /auth/sign-in'] = problem(401, 'unauthenticated')
    const wrong = await signIn(form({ ...RIGHT, password: 'not-it' }))
    const unknown = await signIn(form({ ...RIGHT, email: 'nobody@nowhere.example' }))
    expect(wrong).toMatchObject({ problem: 'credentials' })
    expect(unknown).toEqual(wrong)
    expect(sessionCookies()).toHaveLength(0)
  })

  it('says when to try again after too many tries', async () => {
    answers['POST /auth/sign-in'] = problem(429, 'rate_limited', { 'retry-after': '1440' })
    const before = Date.now()
    const state = await signIn(form(RIGHT))
    expect(state).toMatchObject({ problem: 'tooMany' })
    const wait = Date.parse((state as { retryAt: string }).retryAt) - before
    expect(wait).toBeGreaterThanOrEqual(1439_000)
    expect(wait).toBeLessThan(1450_000)
  })

  it.each([
    ['the API does not answer', down],
    ['the API has an error', problem(500, 'internal_error')]
  ])('does not blame the password when %s', async (_, answer) => {
    answers['POST /auth/sign-in'] = answer
    expect(await signIn(form(RIGHT))).toMatchObject({ problem: 'unavailable' })
  })

  it('does not blame the password when the session cannot be installed', async () => {
    answers['GET /auth/v1/user'] = () => Response.json({ message: 'x' }, { status: 500 })
    expect(await signIn(form(RIGHT))).toMatchObject({ problem: 'unavailable' })
    expect(sessionCookies()).toHaveLength(0)
  })

  it.each([
    [{ email: ' ', password: 'x' }, 'emailEmpty'],
    [{ email: 'sara@dune.example', password: '' }, 'passwordEmpty']
  ])('names the empty field and asks nobody: %j', async (values, expected) => {
    expect(await signIn(form(values))).toMatchObject({ problem: expected })
    expect(calls).toHaveLength(0)
  })

  it('never gives the password back to the page', async () => {
    answers['POST /auth/sign-in'] = problem(401, 'unauthenticated')
    expect(JSON.stringify(await signIn(form(RIGHT)))).not.toContain(RIGHT.password)
  })

  it('keeps the page the person was going to', async () => {
    const to = await target(
      signIn(form({ ...RIGHT, next: '/en/app/comparison?granularity=month' }))
    )
    expect(to.pathname).toBe('/enter')
    expect(to.searchParams.get('next')).toBe('/en/app/comparison?granularity=month')
  })

  it.each(['https://evil.example/en/app', '//evil.example', '/\\evil.example', '/en/sign-in'])(
    'does not follow %s',
    async (next) => {
      const to = await target(signIn(form({ ...RIGHT, next })))
      expect(to.origin).toBe('http://web.test')
      expect(to.pathname).toBe('/enter')
      expect(to.search).not.toMatch(/evil|sign-in/)
    }
  )
})

describe('requestLink', () => {
  it('asks for a sign-in link', async () => {
    const state = await requestLink(form({ kind: 'signIn', email: ' sara@dune.example ' }))
    expect(state).toEqual({ sent: 'sara@dune.example' })
    const [call] = made('POST', '/auth/magic-link')
    // Nothing else: the API refuses a callback address that is not on its list.
    expect(call!.body).toEqual({ email: 'sara@dune.example' })
    expect(made('POST', '/auth/password-reset')).toHaveLength(0)
  })

  it('asks for a password link', async () => {
    const state = await requestLink(form({ kind: 'password', email: 'sara@dune.example' }))
    expect(state).toEqual({ sent: 'sara@dune.example' })
    expect(made('POST', '/auth/password-reset')[0]!.body).toEqual({ email: 'sara@dune.example' })
    expect(made('POST', '/auth/magic-link')).toHaveLength(0)
  })

  it.each(['signIn', 'password'])('reports every problem of a %s link', async (kind) => {
    const path = kind === 'signIn' ? 'POST /auth/magic-link' : 'POST /auth/password-reset'
    const ask = (email: string) => requestLink(form({ kind, email }))

    expect(await ask('')).toMatchObject({ problem: 'emailEmpty' })
    expect(calls).toHaveLength(0)
    answers[path] = problem(429, 'rate_limited', { 'retry-after': '60' })
    expect(await ask('sara@dune.example')).toMatchObject({
      problem: 'tooMany',
      retryAt: expect.any(String)
    })
    // Never "a link is on its way" when none was asked for.
    answers[path] = down
    expect(await ask('sara@dune.example')).toMatchObject({ problem: 'unavailable' })
  })
})

describe('confirmLink', () => {
  const link = (type: string) => form({ token_hash: 'a'.repeat(56), type })

  it.each([
    ['email', '/enter'],
    ['recovery', '/reset-password']
  ])('a good %s link signs in and goes to %s', async (type, path) => {
    const to = await target(confirmLink(link(type)))
    expect(to.pathname).toBe(path)
    // The link's secret does not travel on.
    expect(to.href).not.toContain('a'.repeat(56))
    expect(sessionCookies()).not.toHaveLength(0)
    const [call] = made('POST', '/auth/confirm')
    expect(call!.url.origin).toBe(API)
    expect(call!.body).toEqual({ token_hash: 'a'.repeat(56), type })
    expect(made('POST', '/auth/v1/verify')).toHaveLength(0)
  })

  it('a dead link signs nobody in', async () => {
    answers['POST /auth/confirm'] = problem(401, 'unauthenticated')
    expect(await confirmLink(link('email'))).toMatchObject({ problem: 'link' })
    expect(sessionCookies()).toHaveLength(0)
  })

  it('a link that was not checked is not called dead', async () => {
    answers['POST /auth/confirm'] = down
    expect(await confirmLink(link('email'))).toMatchObject({ problem: 'unavailable' })
    answers['POST /auth/confirm'] = problem(429, 'rate_limited', { 'retry-after': '60' })
    expect(await confirmLink(link('email'))).toMatchObject({ problem: 'tooMany' })
  })
})

describe('setPassword', () => {
  beforeEach(async () => {
    await target(confirmLink(form({ token_hash: 'b'.repeat(56), type: 'recovery' })))
    calls = []
  })
  const NEW = 'fresh-beans-2027'

  it('saves it, then ends the other sessions and keeps this one (R11)', async () => {
    const to = await target(setPassword(form({ password: NEW })))
    expect(to.pathname).toBe('/enter')
    expect(made('PUT', '/auth/v1/user')[0]!.body).toMatchObject({ password: NEW })
    const ended = made('POST', '/auth/v1/logout')
    expect(ended.map((c) => c.url.searchParams.get('scope'))).toEqual(['others'])
    expect(calls.indexOf(ended[0]!)).toBeGreaterThan(
      calls.indexOf(made('PUT', '/auth/v1/user')[0]!)
    )
    expect(sessionCookies()).not.toHaveLength(0)
  })

  it.each([
    ['beans-7', { problem: 'short', length: 7 }],
    ['1234567890', { problem: 'letter' }],
    ['coffee-beans', { problem: 'digit' }],
    ['', { problem: 'passwordEmpty' }]
  ])('refuses %j before asking anyone, and says what to change', async (password, expected) => {
    expect(await setPassword(form({ password }))).toEqual(expected)
    expect(made('PUT', '/auth/v1/user')).toHaveLength(0)
  })

  it('refuses a password found in a data leak', async () => {
    answers['PUT /auth/v1/user'] = () =>
      Response.json(
        { code: 422, error_code: 'weak_password', msg: 'x', weak_password: { reasons: ['pwned'] } },
        { status: 422 }
      )
    expect(await setPassword(form({ password: NEW }))).toMatchObject({ problem: 'leaked' })
    expect(made('POST', '/auth/v1/logout')).toHaveLength(0)
  })

  it('does not say it was saved when it was not', async () => {
    answers['PUT /auth/v1/user'] = () => Response.json({ msg: 'x' }, { status: 500 })
    expect(await setPassword(form({ password: NEW }))).toMatchObject({ problem: 'unavailable' })
    expect(made('POST', '/auth/v1/logout')).toHaveLength(0)
  })

  it('accepts the password the account already has, and still ends the others', async () => {
    answers['PUT /auth/v1/user'] = () =>
      Response.json({ code: 422, error_code: 'same_password', msg: 'x' }, { status: 422 })
    const to = await target(setPassword(form({ password: NEW })))
    expect(to.pathname).toBe('/enter')
    expect(made('POST', '/auth/v1/logout').map((c) => c.url.searchParams.get('scope'))).toEqual([
      'others'
    ])
  })

  it('goes back to the invitation when the second try finds the password saved', async () => {
    // The first try saved it and could not end the other sessions. Supabase then
    // refuses the same password without saying whose it is.
    answers['PUT /auth/v1/user'] = () =>
      Response.json({ code: 422, error_code: 'same_password', msg: 'x' }, { status: 422 })
    answers['GET /auth/v1/user'] = () =>
      Response.json({ ...USER, app_metadata: { created_by: 'invitation' } })
    const to = await target(setPassword(form({ password: NEW })))
    expect(to.pathname).toBe('/invite/accept')
  })

  it('does not pass over other sessions that could not be ended', async () => {
    answers['POST /auth/v1/logout'] = () => Response.json({ msg: 'x' }, { status: 500 })
    expect(await setPassword(form({ password: NEW }))).toMatchObject({ problem: 'unavailable' })
    expect(sessionCookies()).not.toHaveLength(0)
  })

  it('offers a new link when the session has ended', async () => {
    answers['PUT /auth/v1/user'] = () =>
      Response.json({ code: 403, error_code: 'session_not_found', msg: 'x' }, { status: 403 })
    expect(await setPassword(form({ password: NEW }))).toMatchObject({ problem: 'link' })
  })

  it('offers a new link when nobody is signed in', async () => {
    emptyJar()
    expect(await setPassword(form({ password: NEW }))).toMatchObject({ problem: 'link' })
    expect(made('PUT', '/auth/v1/user')).toHaveLength(0)
  })
})

describe('signOut', () => {
  beforeEach(async () => {
    await target(signIn(form(RIGHT)))
    jar.set('active-tenant', 'tenant-1')
    calls = []
  })

  it('ends this session only, clears its cookies and keeps the team for next time', async () => {
    const to = await target(signOut())
    expect(to.pathname).toBe('/sign-in')
    expect(sessionCookies()).toHaveLength(0)
    expect(jar.get('active-tenant')).toBe('tenant-1')
    const ended = made('POST', '/auth/v1/logout')
    expect(ended.map((c) => c.url.searchParams.get('scope'))).toEqual(['local'])
  })

  it.each([
    ['does not answer', down],
    ['has an error', () => Response.json({ msg: 'x' }, { status: 500 })]
  ])('clears the cookies even when Supabase %s', async (_, answer) => {
    // On a shared computer the next person must not find the session.
    answers['POST /auth/v1/logout'] = answer
    const to = await target(signOut())
    expect(to.pathname).toBe('/sign-in')
    expect(sessionCookies()).toHaveLength(0)
    expect(jar.get('active-tenant')).toBe('tenant-1')
  })
})

describe('the log', () => {
  it.each([
    ['does not answer', down],
    ['has an error', problem(500, 'internal_error')]
  ])('says that sign-in broke when the API %s, and nothing about the person', async (_, answer) => {
    const write = vi.spyOn(process.stderr, 'write').mockReturnValue(true)
    answers['POST /auth/sign-in'] = answer
    await signIn(form(RIGHT))
    expect(write).toHaveBeenCalledTimes(1)
    const line = String(write.mock.calls[0]![0])
    expect(line).toContain('POST /auth/sign-in')
    expect(line).not.toContain(RIGHT.email)
    expect(line).not.toContain(RIGHT.password)
  })

  it('has nothing to say about a wrong password', async () => {
    const write = vi.spyOn(process.stderr, 'write').mockReturnValue(true)
    write.mockClear()
    answers['POST /auth/sign-in'] = problem(401, 'unauthenticated')
    await signIn(form(RIGHT))
    expect(write).not.toHaveBeenCalled()
  })
})
