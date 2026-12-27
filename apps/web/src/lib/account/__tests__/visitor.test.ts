// @vitest-environment node
import { afterEach, describe, expect, it, vi } from 'vitest'

import { visitorAddress } from '../visitor'

afterEach(() => vi.unstubAllEnvs())

describe('the visitor address the web forwards to the API', () => {
  it('reads only the header named by CLIENT_ADDRESS_HEADER', () => {
    vi.stubEnv('CLIENT_ADDRESS_HEADER', 'X-Edge-Client-Ip')
    const headers = new Headers({
      'x-edge-client-ip': '203.0.113.7',
      'x-forwarded-for': '198.51.100.9',
      'x-client-address': '198.51.100.10',
      'cf-connecting-ip': '198.51.100.11'
    })
    expect(visitorAddress(headers)).toBe('203.0.113.7')
  })

  it('sends no address when the setting is unset or names no header', () => {
    vi.stubEnv('CLIENT_ADDRESS_HEADER', '')
    expect(visitorAddress(new Headers({ 'x-forwarded-for': '203.0.113.7' }))).toBeNull()
  })

  it('sends no address when the configured header is absent', () => {
    vi.stubEnv('CLIENT_ADDRESS_HEADER', 'X-Edge-Client-Ip')
    expect(visitorAddress(new Headers({ 'x-forwarded-for': '203.0.113.7' }))).toBeNull()
  })

  it('refuses values that are not a single valid IP address', () => {
    vi.stubEnv('CLIENT_ADDRESS_HEADER', 'X-Edge-Client-Ip')
    for (const value of ['', 'not-an-ip', '203.0.113.7, 198.51.100.9', '203.0.113.7:443']) {
      expect(visitorAddress(new Headers({ 'x-edge-client-ip': value }))).toBeNull()
    }
  })

  it('accepts IPv6 as well as IPv4', () => {
    vi.stubEnv('CLIENT_ADDRESS_HEADER', 'X-Edge-Client-Ip')
    expect(visitorAddress(new Headers({ 'x-edge-client-ip': '2001:db8::7' }))).toBe('2001:db8::7')
  })
})
