// @vitest-environment node
import { describe, expect, it } from 'vitest'

import { safeNextPath } from '../next-path'

describe('the address followed after sign-in (FR-010)', () => {
  it('keeps an internal path of the current locale, with a query if present', () => {
    expect(safeNextPath('/en/app/records?company=abc', 'en')).toBe(
      '/en/app/records?company=abc'
    )
    expect(safeNextPath('/ar/app/my-area', 'ar')).toBe('/ar/app/my-area')
  })

  it('falls back inside the product when there is no next address', () => {
    expect(safeNextPath(null, 'en')).toBe('/en/app')
    expect(safeNextPath('', 'ar')).toBe('/ar/app')
  })

  it('refuses other sites and protocol-relative addresses', () => {
    for (const value of [
      'https://evil.example/app',
      'http://evil.example/app',
      'javascript:alert(1)',
      '//evil.example/app',
      '///evil.example/app',
      'app/records'
    ]) {
      expect(safeNextPath(value, 'en'), value).toBe('/en/app')
    }
  })

  it('refuses backslashes and control characters', () => {
    for (const value of [
      '/en\\evil.example',
      '/en/\\evil.example',
      '/en/app\r\nLocation: https://evil.example',
      '/en/app\t'
    ]) {
      expect(safeNextPath(value, 'en'), value).toBe('/en/app')
    }
  })

  it('refuses encoded forms of the same tricks', () => {
    for (const value of [
      '/en/%2f%2fevil.example',
      '/en/%5cevil.example',
      '/en/%5Cevil.example',
      '/en/app/%2e%2e/%2e%2e/evil',
      '/en/app%0d%0aLocation:%20https://evil.example',
      '/%65n/app',
      '/en/%00'
    ]) {
      expect(safeNextPath(value, 'en'), value).toBe('/en/app')
    }
  })

  it('refuses pages of the same locale outside the app', () => {
    for (const value of [
      '/en/sign-in',
      '/en/enter',
      '/en/invite/accept',
      '/en/auth/confirm?type=email',
      '/en/application',
      '/en/app-old/records'
    ]) {
      expect(safeNextPath(value, 'en'), value).toBe('/en/app')
    }
    expect(safeNextPath('/en/app', 'en')).toBe('/en/app')
    expect(safeNextPath('/en/app?region_id=1', 'en')).toBe('/en/app?region_id=1')
  })

  it('refuses a path of the other locale', () => {
    expect(safeNextPath('/ar/app/records', 'en')).toBe('/en/app')
    expect(safeNextPath('/en/app/records', 'ar')).toBe('/ar/app')
  })
})
