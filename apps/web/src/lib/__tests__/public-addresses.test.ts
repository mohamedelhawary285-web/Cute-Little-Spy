import { afterEach, describe, expect, it, vi } from 'vitest'

import { contentPolicy, mapTilesUrl } from '../public-addresses'

afterEach(() => vi.unstubAllEnvs())

describe('the addresses a page may load from', () => {
  it('are read each time, so a restart with new values is enough', () => {
    vi.stubEnv('NEXT_PUBLIC_MAP_TILES_URL', 'https://tiles.example/a/gulf-20261224.pmtiles')
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', 'https://project.example')
    expect(mapTilesUrl()).toBe('https://tiles.example/a/gulf-20261224.pmtiles')
    expect(contentPolicy()).toBe(
      "connect-src 'self' https://tiles.example; " +
        "img-src 'self' data: blob: https://project.example; " +
        "font-src 'self'; worker-src 'self' blob:; frame-ancestors 'none'"
    )
    vi.stubEnv('NEXT_PUBLIC_MAP_TILES_URL', 'https://other.example/b.pmtiles')
    expect(contentPolicy()).toContain("connect-src 'self' https://other.example;")
  })
  it('are only our own when none is set, or one is mistyped', () => {
    vi.stubEnv('NEXT_PUBLIC_MAP_TILES_URL', '')
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', 'not an address')
    expect(mapTilesUrl()).toBeNull()
    expect(contentPolicy()).toBe(
      "connect-src 'self'; img-src 'self' data: blob:; font-src 'self'; " +
        "worker-src 'self' blob:; frame-ancestors 'none'"
    )
  })
})
