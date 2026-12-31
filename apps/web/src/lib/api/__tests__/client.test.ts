// @vitest-environment node
import { describe, expect, it, vi } from 'vitest'

import { createApiClient } from '../client'
import { ApiError } from '../errors'

const config = {
  baseUrl: 'https://api.test',
  getAccessToken: () => 'access-token',
  getTenantId: () => 'tenant-abc',
  getVisitorHeaders: () => ({})
}

function jsonResponse(body: unknown, status: number) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' }
  })
}

describe('the api wrapper', () => {
  it('attaches the access token and the active tenant', async () => {
    let capturedUrl: string | undefined
    let capturedInit: RequestInit | undefined

    const client = createApiClient({
      ...config,
      fetch: vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        capturedUrl = String(input)
        capturedInit = init
        return jsonResponse({ status: 'fresh' }, 200)
      })
    })

    await client.call('read_tenant_tenant_get')

    expect(capturedUrl).toBe('https://api.test/tenant')
    const headers = capturedInit?.headers as Record<string, string> | undefined
    expect(headers?.Authorization).toBe('Bearer access-token')
    expect(headers?.['X-Tenant-Id']).toBe('tenant-abc')
  })

  it('sends the verified visitor address and proxy secret on every call', async () => {
    const seen: Record<string, string>[] = []

    const client = createApiClient({
      ...config,
      getVisitorHeaders: () => ({
        'X-Client-Address': '203.0.113.7',
        'X-Web-Proxy-Secret': 'proxy-shared-secret'
      }),
      fetch: vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        seen.push(init?.headers as Record<string, string>)
        return jsonResponse({}, 200)
      })
    })

    await client.call('read_tenant_tenant_get')
    await client.call('read_me_me_get')

    expect(seen).toHaveLength(2)
    for (const headers of seen) {
      expect(headers['X-Client-Address']).toBe('203.0.113.7')
      expect(headers['X-Web-Proxy-Secret']).toBe('proxy-shared-secret')
    }
  })

  it('drops proxy headers a caller supplied when there is no verified address', async () => {
    let sent: Record<string, string> = {}
    const client = createApiClient({
      ...config,
      fetch: vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        sent = init?.headers as Record<string, string>
        return jsonResponse({}, 200)
      })
    })

    await client.call('read_me_me_get', {
      headers: { 'x-client-address': '198.51.100.9', 'X-Web-Proxy-Secret': 'guess' }
    } as never)

    const names = Object.keys(sent).map((name) => name.toLowerCase())
    expect(names).not.toContain('x-client-address')
    expect(names).not.toContain('x-web-proxy-secret')
  })

  it('omits the tenant header when there is no active tenant', async () => {
    let capturedInit: RequestInit | undefined

    const client = createApiClient({
      ...config,
      getTenantId: () => null,
      fetch: vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        capturedInit = init
        return jsonResponse({}, 200)
      })
    })

    await client.call('read_tenant_tenant_get')

    const headers = capturedInit?.headers as Record<string, string> | undefined
    expect(headers?.['X-Tenant-Id']).toBeUndefined()
  })

  it('sends the query parameters, repeating an array', async () => {
    let capturedUrl: string | undefined

    const client = createApiClient({
      ...config,
      fetch: vi.fn(async (input: RequestInfo | URL) => {
        capturedUrl = String(input)
        return jsonResponse({}, 200)
      })
    })

    await client.call('comparison_analysis_comparison_get', {
      query: { granularity: 'month', period_start: '2026-01-01', competitor_ids: ['a', 'b'] }
    })

    expect(capturedUrl).toContain('granularity=month')
    expect(capturedUrl).toContain('competitor_ids=a')
    expect(capturedUrl).toContain('competitor_ids=b')
  })

  it('turns a problem+json body into a typed error carrying the frozen slug', async () => {
    const client = createApiClient({
      ...config,
      fetch: vi.fn(async () =>
        jsonResponse(
          {
            type: '/problems/tenant_header_missing',
            title: 'Tenant header missing',
            status: 400
          },
          400
        )
      )
    })

    const error = await client.call('read_tenant_tenant_get').catch((cause: unknown) => cause)

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).slug).toBe('tenant_header_missing')
    expect((error as ApiError).problem.status).toBe(400)
  })

  it.each([
    ['1440', 1440],
    ['0', 0],
    [null, null],
    ['Sun, 27 Dec 2026 10:00:00 GMT', null]
  ])('reads a Retry-After of %s as %s seconds', async (header, seconds) => {
    const client = createApiClient({
      ...config,
      fetch: vi.fn(
        async () =>
          new Response('{}', { status: 429, headers: header ? { 'retry-after': header } : {} })
      )
    })

    const error = await client.call('read_tenant_tenant_get').catch((cause: unknown) => cause)

    expect((error as ApiError).retryAfter).toBe(seconds)
  })

  it('falls back to a generic problem when the body is not problem+json', async () => {
    const client = createApiClient({
      ...config,
      fetch: vi.fn(async () => new Response('<html>502</html>', { status: 502 }))
    })

    const error = await client.call('read_tenant_tenant_get').catch((cause: unknown) => cause)

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).problem.status).toBe(502)
  })
})
