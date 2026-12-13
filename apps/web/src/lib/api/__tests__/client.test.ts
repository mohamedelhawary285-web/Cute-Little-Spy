// @vitest-environment node
import { describe, expect, it, vi } from 'vitest'

import { createApiClient } from '../client'
import { ApiError } from '../errors'

const config = {
  baseUrl: 'https://api.test',
  getAccessToken: () => 'access-token',
  getTenantId: () => 'tenant-abc'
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
