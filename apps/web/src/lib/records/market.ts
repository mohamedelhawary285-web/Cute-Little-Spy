import type { ComparisonResponse } from '@cute-little-spy/api-client'

import { spread } from './format'
import type { Company } from './types'

/** The comparison takes at most this many beside us (spec 010 FR-012). */
export const MOST_COMPARED = 10

export type Standing = { id: string; name: string; isOwn: boolean; index: number }

export type PriceIndex =
  | {
      state: 'ready'
      /** Cheapest first. */
      standings: Standing[]
      /** In whole percent: above 0 when we are dearer than the average. */
      ours: number
      records: number
      /** Prices left out because their currency has no exchange rate. */
      skipped: number
      at: string | null
      /** New prices came in and the figures are being worked out again, or could not be. */
      late: 'recomputing' | 'failed' | null
    }
  | { state: 'computing' }
  /** What is missing for a figure, never a zero in its place (US14 scenario 3). */
  | { state: 'missing'; what: 'competitors' | 'ours' | 'theirs' }

/**
 * The price index of each company, 100 being the average of them all. It is
 * the comparison's own figure (spec 010 FR-007); nothing is recalculated.
 */
export function priceIndexOf(answer: ComparisonResponse, companies: Company[]): PriceIndex {
  const prices = answer.figures?.prices
  if (!prices) return { state: 'computing' }
  const standings = companies
    .flatMap((c) => {
      const index = prices[c.id]?.index
      return typeof index === 'number' ? [{ ...c, index: Math.round(index) }] : []
    })
    .sort((a, b) => a.index - b.index || a.name.localeCompare(b.name))
  const own = standings.find((s) => s.isOwn)
  if (!own) return { state: 'missing', what: 'ours' }
  // Alone, we would be exactly average, which says nothing.
  if (standings.length === 1) return { state: 'missing', what: 'theirs' }
  return {
    state: 'ready',
    standings,
    ours: own.index - 100,
    records: standings.reduce((n, s) => n + (prices[s.id]?.records ?? 0), 0),
    skipped: answer.unconvertible_prices ?? 0,
    at: answer.computed_at ?? null,
    late: answer.compute_error ? 'failed' : answer.state === 'stale' ? 'recomputing' : null
  }
}

/**
 * Where everyone stands on the line, in percent from its cheaper end. The
 * average has no mark when a company stands exactly on it: two marks for one
 * value would be drawn apart.
 */
export function placesOf(standings: Standing[]): { places: number[]; average: number | null } {
  const marked = !standings.some((s) => s.index === 100)
  const values = standings.map((s) => s.index)
  const before = values.filter((v) => v < 100).length
  if (marked) values.splice(before, 0, 100)
  const at = spread(
    values.map((v) => v - values[0]!),
    12,
    88,
    Math.min(15, 76 / Math.max(1, values.length - 1))
  )
  const average = marked ? at.splice(before, 1)[0]! : null
  return { places: at, average }
}

/** The month an address asks for, or this one: always its first day. */
export function readMonth(asked: unknown, today: string): string {
  const month = typeof asked === 'string' ? /^(\d{4}-(0[1-9]|1[0-2]))-\d{2}$/.exec(asked) : null
  return `${month && month[1]! >= '2000' ? month[1] : today.slice(0, 7)}-01`
}
