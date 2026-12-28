import { readFileSync } from 'node:fs'
import { join } from 'node:path'

import { describe, expect, it } from 'vitest'

/**
 * The look lives in design/tokens.json (spec 015 FR-074, FR-076). This test is
 * what makes a later change of palette safe: it reads the file, so a new colour
 * that cannot be read fails here and not in front of a customer.
 */
const root = join(__dirname, '..', '..', '..')
const tokens = JSON.parse(readFileSync(join(root, 'design', 'tokens.json'), 'utf8'))
const PALETTE = ['#FCF9F5', '#5C505D', '#D8CBCB', '#2B2B2B']

const colour = (theme: string, name: string): string => tokens.color[theme][name].$value

function luminance(hex: string): number {
  const [r = 0, g = 0, b = 0] = [1, 3, 5].map((at) => {
    const channel = parseInt(hex.slice(at, at + 2), 16) / 255
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrast(a: string, b: string): number {
  const [light = 0, dark = 0] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (light + 0.05) / (dark + 0.05)
}

/** Text on what it is drawn on: 4.5:1. */
const TEXT = [
  ['foreground', 'background'],
  ['foreground', 'card'],
  ['foreground', 'muted'],
  ['mutedForeground', 'background'],
  ['mutedForeground', 'card'],
  ['mutedForeground', 'muted'],
  ['primary', 'background'],
  ['primary', 'card'],
  ['primaryForeground', 'primary'],
  ['destructive', 'background'],
  ['destructive', 'card'],
  ['fieldError', 'background'],
  ['fieldError', 'card'],
  ['chartLabel', 'card']
] as const

/** Edges of controls and chart shapes: 3:1. */
const EDGES = [
  ['input', 'background'],
  ['input', 'card'],
  ['chartOwn', 'card'],
  ['chartCompetitor', 'card'],
  ['logoInk', 'logoTile']
] as const

describe.each(['dark', 'light'])('the %s theme', (theme) => {
  it.each(TEXT)('%s on %s is readable', (text, surface) => {
    expect(contrast(colour(theme, text), colour(theme, surface))).toBeGreaterThanOrEqual(4.5)
  })

  it.each(EDGES)('%s on %s is visible', (edge, surface) => {
    expect(contrast(colour(theme, edge), colour(theme, surface))).toBeGreaterThanOrEqual(3)
  })

  it('uses only the four approved colours, apart from the logo artwork and the field error', () => {
    const others = Object.entries<{ $value: string }>(tokens.color[theme])
      .filter(([name]) => !name.startsWith('logo') && name !== 'fieldError')
      .map(([, token]) => token.$value.toUpperCase())
      .filter((value) => !PALETTE.includes(value))
    expect(others).toEqual([])
  })
})

describe('type', () => {
  it('has the approved sizes and weights and no others', () => {
    const values = (group: string) =>
      Object.values<{ $value: string }>(tokens[group])
        .filter((token) => typeof token === 'object')
        .map((token) => parseFloat(token.$value))
        .sort((a, b) => a - b)
    expect(values('fontSize').map((rem) => rem * 16)).toEqual([12, 14, 16, 20, 28, 44])
    expect(values('fontWeight')).toEqual([300, 400, 600])
  })

  it('draws Latin letters and numbers in Open Sans and Arabic in Noto, in both languages', () => {
    for (const script of ['latin', 'arabic']) {
      expect(tokens.font[script].$value.slice(0, 2)).toEqual([
        'var(--font-open-sans)',
        'var(--font-noto-sans-arabic)'
      ])
    }
  })

  it('keeps the values the already-built pages use, exactly as they were (spec 002 T012)', () => {
    // The account look is additive: these pinned values must not drift, or
    // every page built before it changes appearance without its own approval.
    expect(tokens.font.latin.$value).toEqual([
      'var(--font-open-sans)',
      'var(--font-noto-sans-arabic)',
      'system-ui',
      'sans-serif'
    ])
    expect(tokens.font.arabic.$value).toEqual(tokens.font.latin.$value)
    const sizes = Object.fromEntries(
      Object.entries<{ $value: string }>(tokens.fontSize).map(([name, token]) => [
        name,
        token.$value
      ])
    )
    expect(sizes).toEqual({
      xs: '0.75rem',
      sm: '0.875rem',
      base: '1rem',
      lg: '1.25rem',
      xl: '1.75rem',
      '2xl': '2.75rem'
    })
    const radii = Object.fromEntries(
      Object.entries<{ $value: string }>(tokens.radius).map(([name, token]) => [name, token.$value])
    )
    expect(radii).toEqual({ sm: '0.25rem', md: '0.5rem', lg: '0.75rem' })
    // Additive: account pages and My area only (system font on Apple
    // devices, otherwise Inter; Noto Sans Arabic first for Arabic).
    expect(tokens.accountFont.latin.$value).toEqual([
      '-apple-system',
      'BlinkMacSystemFont',
      'var(--font-inter)',
      'var(--font-noto-sans-arabic)',
      'system-ui',
      'sans-serif'
    ])
    expect(tokens.accountFont.arabic.$value[0]).toBe('var(--font-noto-sans-arabic)')
  })

  it('leaves no default Tailwind colour, size, weight or corner to reach for', () => {
    const css = readFileSync(join(root, 'src', 'styles', 'globals.css'), 'utf8')
    for (const group of ['color', 'text', 'font-weight', 'radius', 'shadow']) {
      expect(css).toContain(`--${group}-*: initial;`)
    }
  })
})
