import { readFileSync } from 'node:fs'
import { join } from 'node:path'

import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import { Logo } from '../logo'

/** The still logo of the app header (spec 015 FR-075, ui-contract §5). */
describe('Logo', () => {
  afterEach(cleanup)

  it('is one image with its name', () => {
    render(<Logo name="LCCS" />)
    expect(screen.getByRole('img', { name: 'LCCS' })).toBeInTheDocument()
  })

  it('hides the eyes from screen readers', () => {
    const { container } = render(<Logo name="LCCS" />)
    const eyes = container.querySelectorAll('[data-eye]')
    expect(eyes).toHaveLength(2)
    for (const eye of eyes) expect(eye).toHaveAttribute('aria-hidden', 'true')
  })

  it('is hidden as a whole when it is decoration', () => {
    const { container } = render(<Logo name={null} />)
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
  })

  it('reserves its size before anything loads, so the page does not move', () => {
    const { container } = render(<Logo name="LCCS" />)
    const svg = container.querySelector('svg')
    const [, , width, height] = (svg?.getAttribute('viewBox') ?? '').split(' ').map(Number)
    expect(Number(svg?.getAttribute('width'))).toBeGreaterThan(0)
    expect(Number(svg?.getAttribute('width')) / Number(svg?.getAttribute('height'))).toBeCloseTo(
      (width ?? 0) / (height ?? 1),
      1
    )
  })

  it('stays still and sends no script: no client directive, effect or handler', () => {
    const source = readFileSync(join(__dirname, '..', 'logo.tsx'), 'utf8')
    expect(source).not.toMatch(/['"]use client['"]|useEffect|addEventListener|on[A-Z]\w+=/)
  })
})
