/**
 * Amounts, dates and price changes as text (spec 015 US12).
 *
 * Amounts arrive as decimal strings and stay strings: a JavaScript number
 * cannot hold the 18 digits the API accepts. Numbers are always in Open Sans,
 * so Arabic uses Latin digits too (ui-contract §4), and every date is
 * Gregorian.
 */

const tag = (locale: string) => `${locale === 'en' ? 'en-GB' : locale}-u-ca-gregory-nu-latn`

function decimalsOf(currency: string): number {
  return (
    new Intl.NumberFormat('en', { style: 'currency', currency }).resolvedOptions()
      .minimumFractionDigits ?? 2
  )
}

export function formatAmount(locale: string, amount: string, currency: string): string {
  const least = decimalsOf(currency)
  return new Intl.NumberFormat(tag(locale), {
    minimumFractionDigits: least,
    maximumFractionDigits: Math.max(least, 4)
  }).format(amount as Intl.StringNumericLiteral)
}

/** A plain date, read and written in UTC so it cannot become the day before. */
export function formatDay(locale: string, day: string): string {
  return new Intl.DateTimeFormat(tag(locale), {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC'
  }).format(new Date(`${day}T00:00:00Z`))
}

/** From one day to another, saying a shared month or year once. */
export function formatSpan(locale: string, from: string, to: string): string {
  return new Intl.DateTimeFormat(tag(locale), {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC'
  }).formatRange(new Date(`${from}T00:00:00Z`), new Date(`${to}T00:00:00Z`))
}

/** From one month to another, as the choice of a period says it. */
export function formatMonths(locale: string, from: string, to: string): string {
  return new Intl.DateTimeFormat(tag(locale), {
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC'
  }).formatRange(new Date(`${from}T00:00:00Z`), new Date(`${to}T00:00:00Z`))
}

/** A mark on the time line: a day and month, a month, or a month with its year. */
export function formatTick(locale: string, day: string, unit: 'day' | 'month' | 'year'): string {
  return new Intl.DateTimeFormat(tag(locale), {
    month: 'short',
    ...(unit === 'day' ? { day: 'numeric' } : {}),
    ...(unit === 'year' ? { year: 'numeric' } : {}),
    timeZone: 'UTC'
  }).format(new Date(`${day}T00:00:00Z`))
}

/** A percentage of an offer, without the zeros the API stores. */
export const formatNumber = (locale: string, value: string) =>
  new Intl.NumberFormat(tag(locale), { maximumFractionDigits: 4 }).format(
    value as Intl.StringNumericLiteral
  )

/** A distance on the ground: metres below 100, then kilometres. */
export function formatDistance(locale: string, metres: number): string {
  const near = metres < 100
  return new Intl.NumberFormat(tag(locale), {
    style: 'unit',
    unit: near ? 'meter' : 'kilometer',
    maximumFractionDigits: !near && metres < 100_000 ? 1 : 0
  }).format(near ? metres : metres / 1000)
}

/**
 * Where distances sit on a line, in percent from the start. In proportion,
 * then pushed apart so that neighbours never cover each other.
 */
export function spread(values: ReadonlyArray<number>, from = 11, to = 95, gap = 8): number[] {
  const most = Math.max(...values, 1)
  const at = values.map((v) => from + (v / most) * (to - from))
  for (let i = 1; i < at.length; i++) at[i] = Math.max(at[i]!, at[i - 1]! + gap)
  for (let i = at.length - 1; i >= 0; i--) {
    at[i] = Math.min(at[i]!, i === at.length - 1 ? to : at[i + 1]! - gap)
  }
  return at.map((p) => Math.round(p * 10) / 10)
}

export function formatMonth(locale: string, time: number): string {
  return new Intl.DateTimeFormat(tag(locale), {
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC'
  }).format(new Date(time))
}

/** A day and time in the customer's timezone. */
export function formatMoment(locale: string, at: string, timeZone: string): string {
  return new Intl.DateTimeFormat(tag(locale), {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone
  }).format(new Date(at))
}

/** Today's date in a timezone, as `YYYY-MM-DD`. */
export function todayIn(timeZone: string, now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat('en-u-ca-gregory-nu-latn', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit'
  }).formatToParts(now)
  const part = (type: string) => parts.find((p) => p.type === type)?.value ?? ''
  return `${part('year')}-${part('month')}-${part('day')}`
}

export type Change = { direction: 'up' | 'down' | 'same'; amount: string; pct: string | null }

/** Null when no change was calculated: a first price, or two currencies. */
export function changeOf(row: { change: string | null; change_pct: string | null }): Change | null {
  if (row.change === null) return null
  const value = Number(row.change)
  return {
    direction: value > 0 ? 'up' : value < 0 ? 'down' : 'same',
    amount: row.change.replace(/^-/, ''),
    pct: row.change_pct?.replace(/^-/, '') ?? null
  }
}

/** The end of the change line: the largest change shown, up to the next 5%. */
export function scaleFor(percentages: ReadonlyArray<string | null>): number {
  const largest = Math.max(0, ...percentages.map((p) => Math.abs(Number(p ?? 0))))
  return Math.max(5, Math.ceil(largest / 5) * 5)
}

/** Where a change is drawn, in percent of the line, whose middle is no change. */
export function barFor(pct: string, scale: number): { from: number; to: number } {
  const end = Math.round((50 + (Number(pct) / scale) * 50) * 100) / 100
  return { from: Math.min(50, end), to: Math.max(50, end) }
}
