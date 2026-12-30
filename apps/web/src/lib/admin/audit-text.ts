import type { AuditEntry } from '@cute-little-spy/api-client'
import type { useTranslations } from 'next-intl'

import { todayIn } from '@/lib/records/format'

/**
 * The activity log as the page shows it (spec 002 T094; US8, FR-043, FR-044):
 * its actions, its filter, and its days in the team's timezone. Nothing here
 * calls the API: see `audit.ts`. What an entry says about its subject is in
 * `audit-detail.ts`.
 */

/** The filter's choices. The API's registry is `audit_actions.py`. */
export const ACTION_GROUPS = [
  {
    key: 'members',
    actions: ['membership.role_changed', 'membership.removed', 'membership.ownership_transferred']
  },
  {
    key: 'invitations',
    actions: [
      'invitation.created',
      'invitation.resent',
      'invitation.revoked',
      'invitation.accepted',
      'invitation.account_requested',
      'invitation.account_created',
      'invitation.addresses_erased'
    ]
  },
  {
    key: 'regions',
    actions: [
      'region.created',
      'region.updated',
      'region.deleted',
      'assignment.granted',
      'assignment.revoked'
    ]
  },
  {
    key: 'records',
    actions: ['market_data.created', 'market_data.updated', 'market_data.deleted']
  },
  {
    key: 'review',
    actions: [
      'review.submitted',
      'review.claimed',
      'review.approved',
      'review.auto_approved',
      'review.bulk_approved',
      'review.rejected',
      'review.correction_requested',
      'review.resubmitted',
      'review.reopened',
      'review.approved_edited',
      'review.deleted_approved'
    ]
  },
  {
    key: 'settings',
    actions: [
      'audit_log.exported',
      'tenant.settings_changed',
      'tenant.auto_approval_changed',
      'mall.created',
      'mall.updated',
      'mall.deleted',
      'price_tiers.created',
      'price_tiers.updated'
    ]
  }
] as const satisfies readonly { key: string; actions: readonly string[] }[]

/** Normally only in the operator's log: they have words, but are not offered. */
export const OPERATOR_ACTIONS = [
  'tenant.suspended',
  'session.started',
  'session.refused',
  'person.erased',
  'platform_admin.bootstrapped'
] as const

const OFFERED: readonly string[] = ACTION_GROUPS.flatMap(
  (group): readonly string[] => group.actions
)
const KNOWN: readonly string[] = [...OFFERED, ...OPERATOR_ACTIONS]

type Translate = ReturnType<typeof useTranslations<'Admin.audit'>>

/** The message of an action, or null when it has no words yet. */
export const actionKey = (action: string): string | null =>
  KNOWN.includes(action) ? action.replace('.', '_') : null

export function actionText(t: Translate, action: string): string {
  const key = actionKey(action)
  return key ? t(`actions.${key}` as Parameters<Translate>[0]) : t('unknown', { code: action })
}

export type AuditFilter = {
  action: string | null
  /** Days as `YYYY-MM-DD`, both included. */
  from: string | null
  to: string | null
  /** The first day is after the last one: nothing is asked for. */
  problem: 'period' | null
}

type Param = string | string[] | undefined

/** The days a filter may name: four digits of a year, and all in one calendar. */
export const FIRST_DAY = '1900-01-01'
export const LAST_DAY = '2999-12-31'
const DAY_MS = 86_400_000

const readDay = (value: Param): string | null => {
  if (typeof value !== 'string' || !/^\d{4}-\d\d-\d\d$/.test(value)) return null
  const time = Date.parse(`${value}T00:00:00Z`)
  // 30 February is either refused or becomes a day in March.
  if (Number.isNaN(time) || new Date(time).toISOString().slice(0, 10) !== value) return null
  return value >= FIRST_DAY && value <= LAST_DAY ? value : null
}

/**
 * What the address asks for. Anything that is not a choice of the form is
 * dropped. The timezone does not change what a day is called, only `toQuery`.
 */
export const readFilter: (search: Record<string, Param>, timezone?: string) => AuditFilter = (
  search
) => {
  const { action } = search
  const from = readDay(search.from)
  const to = readDay(search.to)
  return {
    action: typeof action === 'string' && OFFERED.includes(action) ? action : null,
    from,
    to,
    problem: from && to && from > to ? 'period' : null
  }
}

export const isFiltered = ({ action, from, to }: AuditFilter) => Boolean(action || from || to)

/** The day of a moment in a timezone, as `YYYY-MM-DD`. */
export const dayOf = (at: string, timezone: string) => todayIn(timezone, new Date(at))

/** The clock time of a moment, never a minute that had not come yet. */
export const clockOf = (at: string, timezone: string) =>
  new Intl.DateTimeFormat('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZone: timezone
  }).format(new Date(at))

const dayAfter = (day: string, days: number) =>
  new Date(Date.parse(`${day}T00:00:00Z`) + days * DAY_MS).toISOString().slice(0, 10)

/**
 * The first moment of a day. It is searched for, because a day does not always
 * start at 00:00: in Cairo the clock goes from 00:00 to 01:00 once a year.
 */
function startOf(day: string, timezone: string): string {
  const middle = Date.parse(`${day}T00:00:00Z`) / 1000
  // No timezone is more than 14 hours from UTC.
  let before = middle - 15 * 3600
  let within = middle + 15 * 3600
  while (within - before > 1) {
    const half = Math.floor((before + within) / 2)
    if (todayIn(timezone, new Date(half * 1000)) < day) before = half
    else within = half
  }
  return new Date(within * 1000).toISOString()
}

/** The API's query. Its `to` is not included, so it is the start of the next day. */
export function toQuery(
  { action, from, to }: AuditFilter,
  timezone: string
): { action?: string; from?: string; to?: string } {
  return {
    ...(action ? { action } : {}),
    ...(from ? { from: startOf(from, timezone) } : {}),
    ...(to ? { to: startOf(dayAfter(to, 1), timezone) } : {})
  }
}

function hrefOf(path: string, { action, from, to }: AuditFilter, more: Record<string, string>) {
  const query = new URLSearchParams({
    ...(action ? { action } : {}),
    ...(from ? { from } : {}),
    ...(to ? { to } : {}),
    ...more
  })
  return `${path}${query.size ? `?${query}` : ''}`
}

export const auditHref = (filter: AuditFilter, pages = 1) =>
  hrefOf('/app/admin/audit', filter, pages > 1 ? { pages: String(pages) } : {})

export const downloadHref = (filter: AuditFilter) => hrefOf('/app/admin/audit/download', filter, {})

/** Back to the page, which then says that there is no file. */
export const downloadFailedHref = (filter: AuditFilter) =>
  hrefOf('/app/admin/audit', filter, filter.problem ? {} : { download: 'failed' })

/** Entries under their days, in the order given. */
export function groupByDay<Entry extends Pick<AuditEntry, 'id' | 'created_at'>>(
  entries: readonly Entry[],
  timezone: string
): { day: string; entries: Entry[] }[] {
  const days: { day: string; entries: Entry[] }[] = []
  for (const entry of entries) {
    const day = dayOf(entry.created_at, timezone)
    const last = days.at(-1)
    if (last?.day === day) last.entries.push(entry)
    else days.push({ day, entries: [entry] })
  }
  return days
}

/** "today" and "yesterday" are the team's, not the server's. */
export function nearDay(day: string, timezone: string): 'today' | 'yesterday' | null {
  const today = todayIn(timezone)
  return day === today ? 'today' : day === dayAfter(today, -1) ? 'yesterday' : null
}

const tag = (locale: string) => `${locale === 'ar' ? 'ar' : 'en-GB'}-u-ca-gregory-nu-latn`

/** "21 December 2026", "21 ديسمبر 2026". */
export function dayTitle(locale: string, day: string): string {
  const parts = new Intl.DateTimeFormat(tag(locale), {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC'
  }).formatToParts(new Date(`${day}T00:00:00Z`))
  const part = (type: string) => parts.find((p) => p.type === type)?.value ?? ''
  return `${part('day')} ${part('month')} ${part('year')}`
}

/** The timezone's name in the reader's language. */
export const timezoneName = (locale: string, timezone: string): string =>
  new Intl.DateTimeFormat(tag(locale), { timeZone: timezone, timeZoneName: 'long' })
    .formatToParts(new Date())
    .find((part) => part.type === 'timeZoneName')?.value ?? timezone

/** Enough of an id to tell two people apart. The file has all of it. */
export const shortCode = (id: string) => id.slice(0, 8)

export type AuditPerson =
  | { kind: 'named'; name: string }
  | { kind: 'erased'; code: string }
  | { kind: 'invited' | 'automatic' | 'unknown' }

const BY_THE_INVITED = ['invitation.account_requested', 'invitation.account_created']

/** Who did it. */
export function personOf(entry: AuditEntry): AuditPerson {
  if (!entry.actor_id) {
    return { kind: BY_THE_INVITED.includes(entry.action) ? 'invited' : 'automatic' }
  }
  if (entry.actor_erased) return { kind: 'erased', code: shortCode(entry.actor_id) }
  return entry.actor_name ? { kind: 'named', name: entry.actor_name } : { kind: 'unknown' }
}
