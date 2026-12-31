import type { AuditEntry } from '@cute-little-spy/api-client'
import { notFound } from 'next/navigation'
import { useTranslations } from 'next-intl'
import { getTranslations } from 'next-intl/server'
import type { ReactNode } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { ProblemAlert } from '@/components/account/problem-alert'
import { getAudit, getAuditNames } from '@/lib/admin/audit'
import { detailOf, type AuditDetail } from '@/lib/admin/audit-detail'
import {
  actionText,
  auditHref,
  clockOf,
  dayTitle,
  groupByDay,
  isFiltered,
  nearDay,
  personOf,
  type AuditFilter,
  type AuditPerson
} from '@/lib/admin/audit-text'
import { MOST_PAGES } from '@/lib/admin/invitations'
import { ApiError } from '@/lib/api/errors'
import { cn } from '@/lib/utils'

import { DetailText, PersonText } from './audit-words'
import { ShowMoreMembers } from './member-actions'
import { PageMessage } from './page-parts'
import { logCaught } from '@/lib/log'

/** The entries by day: a table on a wide page, and lists where a table does not fit. */
export async function AuditList({
  filter,
  pages,
  locale,
  timezone
}: {
  filter: AuditFilter
  pages: number
  locale: string
  timezone: string
}) {
  const t = await getTranslations('Admin.audit')
  let found: Awaited<ReturnType<typeof getAudit>>
  let names: Awaited<ReturnType<typeof getAuditNames>>
  try {
    ;[found, names] = await Promise.all([getAudit(filter, pages, timezone), getAuditNames(locale)])
  } catch (cause) {
    logCaught('admin.audit', cause)
    // The role was taken away since the page began: the same answer as without it.
    if (cause instanceof ApiError && cause.problem.status === 403) notFound()
    return (
      <Message mark="bare" title={t('broken')} text={t('brokenText')}>
        {/* A plain anchor: it asks the server for the whole page again. */}
        <a href={`/${locale}${auditHref(filter, pages)}`} className={accountButton('primary')}>
          {t('loadAgain')}
        </a>
      </Message>
    )
  }

  if (!found.items.length) {
    return isFiltered(filter) ? (
      <Message mark="none" title={t('none')} text={t('noneText')}>
        <a href={`/${locale}/app/admin/audit`} className={accountButton('quiet')}>
          {t('showEverything')}
        </a>
      </Message>
    ) : (
      <Message mark="bare" title={t('empty')} text={t('emptyText')} />
    )
  }

  const next = found.failed ? pages : pages + 1
  let index = 0
  const days = groupByDay(found.items, timezone).map(({ day, entries }) => {
    const near = nearDay(day, timezone)
    return {
      day,
      title: near ? t(near) : dayTitle(locale, day),
      rows: entries.map((entry): Row => ({
        id: entry.id,
        index: index++,
        clock: clockOf(entry.created_at, timezone),
        action: entry.action,
        person: personOf(entry),
        detail: detailOf(entry, names)
      }))
    }
  })

  return (
    <>
      <AuditTable days={days} />
      <AuditCards days={days} />
      <div data-audit="list" className="flex flex-wrap items-center gap-x-4">
        {found.failed ? <ProblemAlert text={t('olderBroken')} /> : null}
        <ShowMoreMembers
          // Entries past the last page this list opens are reached by period.
          href={found.more && next <= MOST_PAGES ? auditHref(filter, next) : null}
          shown={found.items.length}
          label={found.failed ? t('loadAgain') : t('older')}
        />
      </div>
    </>
  )
}

/** `bare` hides the filter too; `none` only its link to show everything. */
const Message = ({
  mark,
  ...message
}: {
  mark: 'bare' | 'none'
  title: string
  text: string
  children?: ReactNode
}) => (
  <div data-audit={mark} className="py-7">
    <PageMessage {...message} />
  </div>
)

type Row = {
  id: AuditEntry['id']
  /** Its place in the whole list, for the focus after older ones came. */
  index: number
  clock: string
  action: string
  person: AuditPerson
  detail: AuditDetail | null
}
type Days = { days: { day: string; title: string; rows: Row[] }[] }

/** It gets the focus from a script, after "Show older entries". */
const FOCUSED =
  'focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-muted-foreground'
const CELL = 'border-b border-border py-3.5 text-start align-top'

function AuditTable({ days }: Days) {
  const t = useTranslations('Admin.audit')
  return (
    <table className="hidden w-full table-fixed border-separate border-spacing-0 text-account-sm xl:table">
      <thead>
        <tr>
          {(
            [
              ['time', 'w-23'],
              ['person', 'w-[32%]'],
              ['kind', '']
            ] as const
          ).map(([name, width]) => (
            <th key={name} scope="col" className={cn('relative p-0', width)}>
              <span className="sr-only">{t(name)}</span>
            </th>
          ))}
        </tr>
      </thead>
      {days.map(({ day, title, rows }, place) => (
        <tbody key={day}>
          <tr>
            <th
              scope="rowgroup"
              colSpan={3}
              className={cn(
                'border-b-2 border-foreground pb-2.5 text-start text-account-base font-semibold',
                place && 'pt-8.5'
              )}
            >
              {title}
            </th>
          </tr>
          {rows.map((row) => (
            <tr key={row.id} data-row={row.index} tabIndex={-1} className={FOCUSED}>
              <td className={cn(CELL, 'text-muted-foreground tabular-nums')}>{row.clock}</td>
              <td className={cn(CELL, 'pe-5 font-semibold wrap-anywhere')}>
                <PersonText person={row.person} />
              </td>
              <td className={cn(CELL, 'wrap-anywhere')}>
                {actionText(t, row.action)}
                {row.detail ? (
                  <div className="text-muted-foreground">
                    <DetailText detail={row.detail} />
                  </div>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      ))}
    </table>
  )
}

function AuditCards({ days }: Days) {
  const t = useTranslations('Admin.audit')
  return (
    <div className="flex flex-col gap-5 xl:hidden">
      {days.map(({ day, title, rows }) => (
        <div key={day}>
          <h2 className="pb-2 text-account-base font-semibold">{title}</h2>
          <ul className="rounded-account-group bg-muted text-account-sm">
            {rows.map((row) => (
              <li
                key={row.id}
                data-row={row.index}
                tabIndex={-1}
                className={cn('group/row relative rounded-account-group px-4 py-3', FOCUSED)}
              >
                <span
                  aria-hidden="true"
                  className="absolute inset-x-4 top-0 h-px bg-background group-first/row:hidden"
                />
                <div className="flex justify-between gap-3 text-account-base">
                  <span className="min-w-0 font-semibold wrap-anywhere">
                    {actionText(t, row.action)}
                  </span>
                  <span className="tabular-nums">{row.clock}</span>
                </div>
                {row.detail ? (
                  <p className="wrap-anywhere">
                    <DetailText detail={row.detail} />
                  </p>
                ) : null}
                <p className="wrap-anywhere text-muted-foreground">
                  <PersonText person={row.person} />
                </p>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  )
}
