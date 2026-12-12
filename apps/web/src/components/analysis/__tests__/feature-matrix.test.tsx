import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import {
  FeatureMatrix,
  type FeatureMatrixLabels,
  type MatrixCompany,
  type MatrixFeature
} from '../feature-matrix'

/**
 * T040, the matrix half: the three cell states are visually distinct WITHOUT
 * relying on colour alone (ui-contract §4, FR-003, US9 scenario 2) — the
 * correctness requirement, not a styling preference.
 *
 * Distinction is asserted on the two carriers that survive a screen reader
 * and a colour-vision deficiency: the GLYPH and the WORD. The colour class
 * is present too, but the test never treats it as the carrier.
 */

const labels: FeatureMatrixLabels = {
  feature: 'Feature',
  ownCompany: 'Us',
  holds: 'Holds',
  doesNotHold: 'Does not hold',
  notKnown: 'Not known',
  leads: 'We lead',
  lags: 'We lag',
  level: 'Level'
}

const companies: MatrixCompany[] = [
  { id: 'competitor-a', name: 'Competitor A', isOwn: false },
  { id: 'own-co', name: 'Acme Retail Co', isOwn: true },
  { id: 'competitor-b', name: 'Competitor B', isOwn: false }
]

const features: MatrixFeature[] = [
  {
    id: 'feature-1',
    cells: { 'own-co': 'holds', 'competitor-a': 'does_not_hold', 'competitor-b': 'not_known' },
    ownPosition: 'leads'
  },
  {
    id: 'feature-2',
    cells: { 'own-co': 'does_not_hold', 'competitor-a': 'holds', 'competitor-b': 'holds' },
    ownPosition: 'lags'
  }
]

describe('the feature matrix', () => {
  it('renders the three cell states as three distinct word-plus-glyph pairs', () => {
    render(<FeatureMatrix companies={companies} features={features} labels={labels} />)

    // The three states of feature-1's row, one cell each — distinct WORDS.
    expect(screen.getAllByText('Holds').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Does not hold').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Not known').length).toBeGreaterThan(0)

    // And distinct GLYPHS, which is what makes the distinction survive the
    // absence of colour entirely.
    const glyphsFor = (word: string) =>
      screen
        .getAllByText(word)
        .map((node) => node.closest('td')?.textContent ?? '')

    expect(glyphsFor('Holds').some((text) => text.includes('✓'))).toBe(true)
    expect(glyphsFor('Does not hold').some((text) => text.includes('✕'))).toBe(true)
    expect(glyphsFor('Not known').some((text) => text.includes('?'))).toBe(true)
  })

  it('sorts our company first and marks it, whatever order it arrives in', () => {
    render(<FeatureMatrix companies={companies} features={features} labels={labels} />)

    const headers = screen.getAllByRole('columnheader')
    // The first company column is ours (the feature column is a
    // columnheader too, so index 1 is the first company).
    const firstCompanyHeader = headers.at(1)?.textContent ?? ''
    expect(firstCompanyHeader).toContain('Acme Retail Co')
    expect(firstCompanyHeader).toContain('Us')
  })

  it('marks whether we lead, lag or are level on each feature', () => {
    render(<FeatureMatrix companies={companies} features={features} labels={labels} />)

    const rowHeaders = screen.getAllByRole('rowheader')
    expect((rowHeaders.at(0)?.textContent ?? '').includes('We lead')).toBe(true)
    expect((rowHeaders.at(1)?.textContent ?? '').includes('We lag')).toBe(true)
  })

  it('renders a missing cell as not known, never as an empty cell', () => {
    const sparse: MatrixFeature[] = [
      { id: 'feature-3', cells: { 'own-co': 'holds' }, ownPosition: null }
    ]

    render(<FeatureMatrix companies={companies} features={sparse} labels={labels} />)

    // Competitor A's cell has no value in the data — the contract permits no
    // missing keys on the wire, but a rendering that dropped the cell would
    // break the column alignment, so it renders as not_known.
    const row = screen.getByRole('row', { name: /feature-3/ })
    expect((row.textContent ?? '').includes('Not known')).toBe(true)
  })
})
