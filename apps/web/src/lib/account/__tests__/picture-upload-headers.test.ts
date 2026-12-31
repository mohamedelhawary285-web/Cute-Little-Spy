// @vitest-environment node
import { afterEach, expect, it, vi } from 'vitest'

vi.mock('server-only', () => ({}))
vi.mock('@/lib/auth/server', () => ({
  getServerApiContext: async () => ({ getAccessToken: () => 'token', getTenantId: () => 'tenant' })
}))
vi.mock('@/lib/records/server', () => ({
  getApi: async () => ({ tenantId: 'tenant', client: {} })
}))
vi.mock('@/lib/records/review', () => ({ sendForReview: vi.fn() }))

import { POST } from '../../../../app/api/pictures/route'

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

it('a picture upload carries the visitor address like every other API call', async () => {
  vi.stubEnv('CLIENT_ADDRESS_HEADER', 'X-Edge-Client-Ip')
  vi.stubEnv('WEB_PROXY_SECRET', 'shared')
  const send = vi.fn<(url: URL, init: RequestInit) => Promise<Response>>(async () =>
    Response.json({ type: 'about:blank', title: 'x', status: 404 }, { status: 404 })
  )
  vi.stubGlobal('fetch', send)

  await POST(
    new Request('http://localhost/api/pictures?tenant=tenant', {
      method: 'POST',
      headers: {
        'content-type': 'multipart/form-data; boundary=x',
        'sec-fetch-site': 'same-origin',
        'x-edge-client-ip': '203.0.113.7',
        'x-client-address': '198.51.100.9'
      },
      body: '--x--'
    })
  )

  const sent = send.mock.calls[0]![1].headers as Headers
  expect(sent.get('x-client-address')).toBe('203.0.113.7')
  expect(sent.get('x-web-proxy-secret')).toBe('shared')
})
