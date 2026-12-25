import { describe, expect, it } from 'vitest'

import { barFor, changeOf, formatAmount, formatDay, scaleFor, todayIn } from '../format'
import { readAmount, readWebsite } from '../input'

describe('amounts and dates', () => {
  it('writes an amount with the decimals its currency uses, in both languages', () => {
    expect(formatAmount('en', '44', 'SAR')).toBe('44.00')
    expect(formatAmount('en', '1234.5', 'KWD')).toBe('1,234.500')
    expect(formatAmount('en', '0.1255', 'SAR')).toBe('0.1255')
    // Numbers are Open Sans in Arabic too, so the digits are Latin.
    expect(formatAmount('ar', '44', 'SAR')).toBe('44.00')
  })

  it('keeps every digit of the widest amount the API accepts', () => {
    expect(formatAmount('en', '12345678901234.5678', 'SAR')).toBe('12,345,678,901,234.5678')
  })

  it('does not move a day into another one, and uses the Gregorian calendar', () => {
    expect(formatDay('en', '2026-10-01')).toBe('1 Oct 2026')
    expect(formatDay('ar', '2026-10-01')).toContain('2026')
  })

  it('knows today where the customer is', () => {
    const late = new Date('2026-12-24T22:30:00Z')
    expect(todayIn('Asia/Riyadh', late)).toBe('2026-12-25')
    expect(todayIn('UTC', late)).toBe('2026-12-24')
  })
})

describe('the change between two prices', () => {
  it('names the direction and drops the sign', () => {
    expect(changeOf({ change: '5.00', change_pct: '12.8' })).toEqual({
      direction: 'up',
      amount: '5.00',
      pct: '12.8'
    })
    expect(changeOf({ change: '-3.00', change_pct: '-9.7' })).toEqual({
      direction: 'down',
      amount: '3.00',
      pct: '9.7'
    })
    expect(changeOf({ change: '0.00', change_pct: '0.0' })?.direction).toBe('same')
    expect(changeOf({ change: null, change_pct: null })).toBeNull()
  })

  it('fits the line to the largest change on the page', () => {
    expect(scaleFor(['12.8', '-9.7', null])).toBe(15)
    expect(scaleFor([null])).toBe(5)
    expect(barFor('12.8', 15)).toEqual({ from: 50, to: 92.67 })
    expect(barFor('-15', 15)).toEqual({ from: 0, to: 50 })
  })
})

describe('an amount someone typed', () => {
  it.each([
    ['44', '44'],
    [' 44.50 ', '44.50'],
    ['1,234.5', '1234.5'],
    ['٤٤٫٥', '44.5'],
    ['١٬٢٣٤', '1234'],
    ['۴۴', '44'],
    ['0', '0']
  ])('reads %s', (typed, read) => {
    expect(readAmount(typed)).toBe(read)
  })

  it.each(['', 'abc', '-5', '1.23456', '44,5', '1,23', '1e5', '123456789012345'])(
    'refuses %s rather than guessing',
    (typed) => {
      expect(readAmount(typed)).toBeNull()
    }
  )
})

describe('a typed website', () => {
  it.each([
    ['https://example.com/a?b=1', 'https://example.com/a?b=1'],
    ['http://example.com', 'http://example.com'],
    [' example.com ', 'https://example.com']
  ])('reads %s', (typed, address) => expect(readWebsite(typed)).toBe(address))

  it.each([
    'not an address',
    'example',
    'javascript:alert(1)',
    'ftp://example.com',
    'https://',
    'https://me@example.com'
  ])('refuses %s', (typed) => expect(readWebsite(typed)).toBeNull())
})
