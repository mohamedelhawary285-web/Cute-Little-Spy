import { describe, expect, it } from 'vitest'

import { directionFor, isRtl } from '../direction'
import { routing } from '../routing'

describe('routing', () => {
  it('supports English and Arabic', () => {
    expect(routing.locales).toEqual(['en', 'ar'])
  })

  it('defaults to English and prefixes every URL with the locale', () => {
    expect(routing.defaultLocale).toBe('en')
    expect(routing.localePrefix).toBe('always')
  })
})

describe('direction', () => {
  it('treats Arabic as right-to-left and English as left-to-right', () => {
    expect(isRtl('ar')).toBe(true)
    expect(isRtl('en')).toBe(false)
    expect(directionFor('ar')).toBe('rtl')
    expect(directionFor('en')).toBe('ltr')
  })
})
