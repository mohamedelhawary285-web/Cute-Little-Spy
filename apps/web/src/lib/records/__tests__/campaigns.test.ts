import { describe, expect, it } from 'vitest'

import {
  barOf,
  overlaps,
  periodChoices,
  placeOf,
  readPeriod,
  spanAround,
  spanOf,
  statusOf,
  ticksOf
} from '../campaigns'
import { formatMonths, formatSpan } from '../format'

const TODAY = '2026-12-24'
const run = (starts_on: string, ends_on: string | null = null) => ({ starts_on, ends_on })

describe('the status of a campaign', () => {
  it('counts its first and last day as running', () => {
    expect(statusOf(run('2026-12-01', TODAY), TODAY)).toBe('running')
    expect(statusOf(run(TODAY), TODAY)).toBe('running')
    expect(statusOf(run('2026-12-25'), TODAY)).toBe('upcoming')
    expect(statusOf(run('2026-12-01', '2026-12-23'), TODAY)).toBe('ended')
  })
})

describe('periods', () => {
  it('put a campaign in every month it touches, and an open one in all later ones', () => {
    const both = run('2026-01-20', '2026-02-10')
    const inMonth = (r: ReturnType<typeof run>, m: string) => overlaps(r, spanOf(m, TODAY)!)
    expect(['2025-12', '2026-01', '2026-02', '2026-03'].map((m) => inMonth(both, m))).toEqual([
      false,
      true,
      true,
      false
    ])
    expect(inMonth(run('2026-02-15'), '2030-07')).toBe(true)
    expect(inMonth(run('2026-02-15'), '2026-01')).toBe(false)
  })

  it('cover whole months, a leap February included', () => {
    expect(spanOf('', TODAY)).toEqual({ from: '2026-08-01', to: '2027-02-28' })
    expect(spanOf('2028-02', TODAY)).toEqual({ from: '2028-02-01', to: '2028-02-29' })
    expect(spanOf('2026', TODAY)).toEqual({ from: '2026-01-01', to: '2026-12-31' })
    expect(spanOf('all', TODAY)).toBeNull()
  })

  it('ignore what an address should not say, and keep a choice that is not in the list', () => {
    expect(['2026-13', 'soon', '1999', undefined, ['2026']].map(readPeriod)).toEqual(
      Array(5).fill('')
    )
    expect(readPeriod('2026-12')).toBe('2026-12')
    const { months, years } = periodChoices(TODAY, '2021-05')
    expect([months[0], months.at(-1), months.length]).toEqual(['2027-03', '2021-05', 17])
    expect(years).toEqual(['2027', '2026', '2025'])
  })
})

describe('the time line', () => {
  const span = { from: '2026-12-01', to: '2026-12-31' }

  it('draws a campaign by its days, cut at both ends', () => {
    expect(placeOf('2026-12-01', span)).toBe(0)
    expect(barOf(run('2026-12-01', '2026-12-31'), span)).toEqual({ from: 0, size: 100 })
    expect(barOf(run('2025-01-01'), span)).toEqual({ from: 0, size: 100 })
    const day = barOf(run('2026-12-31', '2026-12-31'), { from: '2020-01-01', to: '2026-12-31' })
    expect(day.size).toBeGreaterThanOrEqual(1.5)
    expect(day.from + day.size).toBeLessThanOrEqual(100)
  })

  it('never runs on for years because of one far end', () => {
    expect(spanAround([run('2025-03-10', '2099-01-01')], TODAY)).toEqual({
      from: '2025-03-01',
      to: '2027-12-31'
    })
    expect(spanAround([], TODAY)).toEqual(span)
  })

  it('marks weeks of a month, months of a year, and fewer of many years', () => {
    expect(ticksOf(span)).toEqual({
      days: ['2026-12-01', '2026-12-08', '2026-12-15', '2026-12-22'],
      unit: 'day'
    })
    expect(ticksOf({ from: '2026-01-01', to: '2026-12-31' }).days).toHaveLength(12)
    const many = ticksOf({ from: '2020-01-01', to: '2026-12-31' })
    expect(many.unit).toBe('year')
    expect(many.days.length).toBeLessThanOrEqual(6)
  })

  it('names the months of a period', () => {
    expect(formatMonths('en', '2026-08-01', '2027-02-28')).toMatch(/^Aug 2026.+Feb 2027$/)
  })

  it('writes both days, with Latin digits in Arabic', () => {
    expect(formatSpan('en', '2026-12-01', '2027-01-15')).toMatch(/^1 Dec 2026.+15 Jan 2027$/)
    expect(formatSpan('en', '2026-12-01', '2026-12-01')).toBe('1 Dec 2026')
    expect(formatSpan('ar', '2026-12-01', '2027-01-15')).toMatch(/15 .*2027/)
  })
})
