/**
 * When campaigns and offers run, and where that is on the page's time line
 * (spec 015 US2). Days are `YYYY-MM-DD` text, compared as text and counted in
 * UTC, so no timezone can move one. "Today" is the customer's own day.
 */

export type Dated = { starts_on: string; ends_on: string | null }
export const STATUSES = ['running', 'upcoming', 'ended'] as const
export type Status = (typeof STATUSES)[number]
/** Both days are inside. */
export type Span = { from: string; to: string }

/** The last day still counts as running, as in the API. */
export function statusOf(record: Dated, today: string): Status {
  if (record.starts_on > today) return 'upcoming'
  return record.ends_on !== null && record.ends_on < today ? 'ended' : 'running'
}

/** No end date is no known end, so it is in every span after its start. */
export const overlaps = (record: Dated, span: Span) =>
  record.starts_on <= span.to && (record.ends_on === null || record.ends_on >= span.from)

const DAY = 86_400_000
const days = (day: string) => Date.parse(`${day}T00:00:00Z`) / DAY
const dayOf = (count: number) => new Date(count * DAY).toISOString().slice(0, 10)

/** The first day of the month `offset` months from the one `day` is in. */
export function monthStart(day: string, offset = 0): string {
  return new Date(Date.UTC(Number(day.slice(0, 4)), Number(day.slice(5, 7)) - 1 + offset, 1))
    .toISOString()
    .slice(0, 10)
}
const monthEnd = (day: string, offset = 0) => dayOf(days(monthStart(day, offset + 1)) - 1)

/** `''` the months around today, `all`, a month `2026-12` or a year `2026`. */
export function readPeriod(asked: unknown): string {
  return typeof asked === 'string' && /^(all|20\d{2}(-(0[1-9]|1[0-2]))?)$/.test(asked) ? asked : ''
}

/** The days a period covers; null for all of them. */
export function spanOf(period: string, today: string): Span | null {
  if (period === 'all') return null
  if (period === '') return { from: monthStart(today, -4), to: monthEnd(today, 2) }
  if (period.length === 4) return { from: `${period}-01-01`, to: `${period}-12-31` }
  return { from: `${period}-01`, to: monthEnd(`${period}-01`) }
}

/** The months and years offered, newest first; one that was asked for is added. */
export function periodChoices(
  today: string,
  chosen: string
): { months: string[]; years: string[] } {
  const months = Array.from({ length: 16 }, (_, i) => monthStart(today, 3 - i).slice(0, 7))
  const year = Number(today.slice(0, 4))
  const years = [year + 1, year, year - 1].map(String)
  if (chosen.length === 7 && !months.includes(chosen)) months.push(chosen)
  if (chosen.length === 4 && !years.includes(chosen)) years.push(chosen)
  return { months: months.sort().reverse(), years: years.sort().reverse() }
}

/** What the line shows when no period limits it: every record, but at most a year ahead. */
export function spanAround(records: readonly Dated[], today: string): Span {
  const first = records.map((r) => r.starts_on).sort()[0] ?? today
  const last = records
    .map((r) => r.ends_on ?? r.starts_on)
    .concat(today)
    .sort()
    .at(-1)!
  const limit = monthEnd(today, 12)
  return {
    from: monthStart(first < today ? first : today),
    to: monthEnd(last) < limit ? monthEnd(last) : limit
  }
}

const percent = (value: number) => Math.round(Math.min(100, Math.max(0, value)) * 100) / 100

/** Where a day begins on the line, in percent from its start. */
export const placeOf = (day: string, span: Span) =>
  percent(((days(day) - days(span.from)) / (days(span.to) + 1 - days(span.from))) * 100)

/** Where a record is drawn. A single day of a long line keeps a visible width. */
export function barOf(record: Dated, span: Span): { from: number; size: number } {
  const end = record.ends_on === null ? 100 : placeOf(dayOf(days(record.ends_on) + 1), span)
  const from = Math.min(placeOf(record.starts_on, span), 98.5)
  return { from, size: percent(Math.max(end - from, 1.5)) }
}

/** The marks above the line: weeks of one month, or at most twelve months. */
export function ticksOf(span: Span): { days: string[]; unit: 'day' | 'month' | 'year' } {
  if (span.from.slice(0, 7) === span.to.slice(0, 7)) {
    return { days: [1, 8, 15, 22].map((d) => dayOf(days(span.from) + d - 1)), unit: 'day' }
  }
  const all: string[] = []
  for (let at = span.from; at <= span.to; at = monthStart(at, 1)) all.push(at)
  const step = all.length > 12 ? Math.ceil(all.length / 6) : 1
  return { days: all.filter((_, i) => i % step === 0), unit: step > 1 ? 'year' : 'month' }
}
