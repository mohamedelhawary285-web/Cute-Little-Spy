// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { onRequestError } from '../../../instrumentation'
import { createApiClient } from '../api/client'
import { ApiError, fallbackProblem } from '../api/errors'
import { logCaught, logFault, orElse } from '../log'

/** What reaches the error stream, line by line. */
let raw: string[]
const lines = () => raw.map((line) => JSON.parse(line) as Record<string, unknown>)

beforeEach(() => {
  raw = []
  vi.spyOn(process.stderr, 'write').mockImplementation((text) => {
    raw.push(String(text))
    return true
  })
})

const client = (answer: () => Response | Promise<Response>) =>
  createApiClient({
    baseUrl: 'https://api.test',
    getAccessToken: () => 'secret-token',
    getTenantId: () => 'tenant-abc',
    getVisitorHeaders: () => ({ 'X-Web-Proxy-Secret': 'proxy-secret' }),
    fetch: async () => answer()
  })
const problem = (status: number, slug: string) => () =>
  new Response(
    JSON.stringify({ type: `/problems/${slug}`, title: 'T', status, instance: 'req-1' }),
    { status, headers: { 'x-request-id': 'req-1' } }
  )

describe('a call to the API', () => {
  it('is written when the API broke, with the id that finds it in the log of the API', async () => {
    await expect(
      client(problem(500, 'internal_error')).call('read_tenant_tenant_get')
    ).rejects.toBeInstanceOf(ApiError)
    expect(raw).toHaveLength(1)
    expect(raw[0]).toMatch(/^[^\n]+\n$/)
    expect(lines()[0]).toMatchObject({
      level: 'error',
      source: 'web',
      event: 'api_failed',
      operation: 'read_tenant_tenant_get',
      status: 500,
      problem: '/problems/internal_error',
      request_id: 'req-1',
      tenant_id: 'tenant-abc',
      duration_ms: expect.any(Number)
    })
    expect(raw[0]).not.toMatch(/secret/)
  })

  it('is written when nothing answered, with the reason', async () => {
    const down = client(() => {
      throw new TypeError('fetch failed', { cause: { code: 'ECONNREFUSED' } })
    })
    await expect(down.call('read_me_me_get')).rejects.toThrow('fetch failed')
    expect(lines()).toMatchObject([{ operation: 'read_me_me_get', code: 'ECONNREFUSED' }])
  })

  it('is written when the answer cannot be read, without quoting it', async () => {
    const garbled = client(() => new Response('{"access_token": "abc', { status: 200 }))
    await expect(garbled.call('read_me_me_get')).rejects.toThrow()
    expect(lines()).toMatchObject([{ error: 'SyntaxError' }])
    expect(raw[0]).not.toContain('access_token')
  })

  it('is written when something else answered in the place of the API', async () => {
    const proxy = client(() => new Response('<html>404</html>', { status: 404 }))
    await expect(proxy.call('read_me_me_get')).rejects.toBeInstanceOf(ApiError)
    expect(lines()).toMatchObject([{ operation: 'read_me_me_get', status: 404 }])
  })

  it('never quotes a header that could not be sent', async () => {
    const refused = client(() => {
      new Headers({ 'X-Web-Proxy-Secret': 'proxy\nsecret' })
      return new Response('{}')
    })
    await expect(refused.call('read_me_me_get')).rejects.toThrow('secret')
    expect(raw).toHaveLength(1)
    expect(raw[0]).not.toMatch(/secret/)
  })

  it.each([401, 403, 404, 409, 422, 429])('is not written when the API says %i', async (status) => {
    await expect(client(problem(status, 'x')).call('read_me_me_get')).rejects.toThrow()
    expect(raw).toEqual([])
  })
})

describe('a fault that a page caught', () => {
  it('is written once, however many hands it goes through', async () => {
    const cause = await client(problem(500, 'x'))
      .call('read_me_me_get')
      .catch((error: unknown) => error)
    logCaught('members', cause)
    logCaught('page', cause)
    expect(raw).toHaveLength(1)
  })

  it('is written when it is our own mistake', () => {
    logCaught('regions', new TypeError("Cannot read properties of undefined (reading 'id')"))
    expect(lines()[0]).toMatchObject({
      event: 'failed',
      where: 'regions',
      error: 'TypeError',
      message: "Cannot read properties of undefined (reading 'id')",
      stack: expect.stringContaining('log.test.ts')
    })
  })

  it('is written when it did not come through the client', () => {
    logCaught('pictures', new ApiError({ ...fallbackProblem(502), instance: 'req-2' }))
    expect(lines()).toMatchObject([{ where: 'pictures', status: 502, request_id: 'req-2' }])
  })

  it('is not written for a refusal, or for the way Next.js leaves a function', () => {
    logCaught(
      'members',
      new ApiError({ type: '/problems/forbidden', title: 'Forbidden', status: 403 })
    )
    logCaught('email', Object.assign(new Error('Auth session missing!'), { status: 400 }))
    logCaught('list', Object.assign(new Error('NEXT_REDIRECT'), { digest: 'NEXT_REDIRECT;/x' }))
    expect(raw).toEqual([])
  })

  it('goes on with the value it was given', async () => {
    expect(await Promise.reject(new Error('x')).catch(orElse('pictures', []))).toEqual([])
    expect(lines()).toMatchObject([{ where: 'pictures' }])
  })

  it('leaves out what the sign-in service says, which may name an address', () => {
    logFault(
      'auth_failed',
      {},
      Object.assign(new Error('sara@dune.example'), { __isAuthError: true })
    )
    expect(raw[0]).not.toContain('sara')
  })

  it('never breaks the page it is about', () => {
    vi.mocked(process.stderr.write).mockImplementation(() => {
      throw new Error('the stream is closed')
    })
    expect(() => logCaught('x', new Error('y'))).not.toThrow()
  })
})

describe('a fault that nobody caught', () => {
  it('is written with the code the visitor sees, and never with the address', async () => {
    await onRequestError(
      Object.assign(new Error('boom'), { digest: '123456' }),
      { path: '/en/auth/confirm?token_hash=link-secret', method: 'GET', headers: {} },
      {
        routerKind: 'App Router',
        routePath: '/[locale]/auth/confirm',
        routeType: 'render',
        renderSource: 'react-server-components',
        revalidateReason: undefined
      }
    )
    expect(lines()).toMatchObject([
      { event: 'uncaught', digest: '123456', route: 'GET /[locale]/auth/confirm', message: 'boom' }
    ])
    expect(raw[0]).not.toContain('link-secret')
  })
})
