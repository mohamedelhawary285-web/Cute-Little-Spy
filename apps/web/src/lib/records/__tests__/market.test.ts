import type { ComparisonResponse } from '@cute-little-spy/api-client'
import { describe, expect, it } from 'vitest'

import { placesOf, priceIndexOf, readMonth } from '../market'

const us = { id: 'u', name: 'Us', isOwn: true }
const rivals = ['a', 'b', 'c'].map((id) => ({ id, name: id.toUpperCase(), isOwn: false }))
const companies = [us, ...rivals]

const answer = (index: Record<string, number | null>, more: Partial<ComparisonResponse> = {}) =>
  ({
    state: 'fresh',
    computed_at: '2026-12-24T06:00:00Z',
    figures: {
      prices: Object.fromEntries(
        Object.entries(index).map(([id, value]) => [id, { index: value, records: 2 }])
      )
    },
    ...more
  }) as unknown as ComparisonResponse

describe('the price index', () => {
  it('puts the cheapest first and says how far we are from the average', () => {
    const found = priceIndexOf(answer({ u: 104.4, a: 91.2, b: 107.6 }), companies)
    expect(found).toMatchObject({ state: 'ready', ours: 4, records: 6, skipped: 0, late: null })
    expect(found.state === 'ready' && found.standings.map((s) => [s.id, s.index])).toEqual([
      ['a', 91],
      ['u', 104],
      ['b', 108]
    ])
  })

  it('says what is missing instead of a number', () => {
    expect(priceIndexOf(answer({ a: 91 }), companies)).toEqual({ state: 'missing', what: 'ours' })
    expect(priceIndexOf(answer({ u: null, a: 91 }), companies)).toMatchObject({ what: 'ours' })
    // Alone we would be exactly average, which says nothing.
    expect(priceIndexOf(answer({ u: 100, a: null }), companies)).toMatchObject({ what: 'theirs' })
  })

  it('says when the figures are late or not there yet', () => {
    const prices = { u: 96, a: 104 }
    expect(priceIndexOf(answer(prices, { state: 'stale' }), companies)).toMatchObject({
      late: 'recomputing'
    })
    expect(
      priceIndexOf(answer(prices, { state: 'stale', compute_error: 'x' }), companies)
    ).toMatchObject({ late: 'failed' })
    expect(priceIndexOf(answer({}, { state: 'computing', figures: null }), companies)).toEqual({
      state: 'computing'
    })
    expect(priceIndexOf(answer(prices, { unconvertible_prices: 3 }), companies)).toMatchObject({
      skipped: 3
    })
  })
})

describe('the places on the line', () => {
  const at = (...values: number[]) =>
    placesOf(values.map((index, i) => ({ id: String(i), name: '', isOwn: false, index })))

  it('keeps the order, with the average between the two sides', () => {
    const { places, average } = at(91, 98, 104, 107)
    expect(places).toHaveLength(4)
    expect(places[1]!).toBeLessThan(average!)
    expect(average!).toBeLessThan(places[2]!)
  })

  it('stays on the line and keeps the circles apart when prices are close', () => {
    for (const values of [
      [99, 99, 101, 101, 102],
      [20, 99, 101, 400],
      [98, 98]
    ]) {
      const { places, average } = at(...values)
      const all = [...places, average!].sort((a, b) => a - b)
      expect(all[0]!).toBeGreaterThanOrEqual(12)
      expect(all.at(-1)!).toBeLessThanOrEqual(88)
      all.slice(1).forEach((p, i) => expect(p - all[i]!).toBeGreaterThan(14.9))
    }
  })

  it('has no second mark when a company stands on the average', () => {
    expect(at(90, 100, 110).average).toBeNull()
  })
})

it('a month is always the first day of a real one', () => {
  expect(readMonth('2026-10-17', '2026-12-24')).toBe('2026-10-01')
  for (const asked of [undefined, ['2026-10-01'], '2026-13-01', '0001-01-01', 'x']) {
    expect(readMonth(asked, '2026-12-24')).toBe('2026-12-01')
  }
})
