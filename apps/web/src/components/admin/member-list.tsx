import { notFound } from 'next/navigation'
import { getTranslations } from 'next-intl/server'
import type { ReactNode } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { Link } from '@/i18n/navigation'
import type { Role } from '@/lib/admin/access'
import {
  membersHref,
  toMemberRow,
  toTransfer,
  type MemberRow,
  type Transfer
} from '@/lib/admin/members'
import { getEveryMember, getMembers } from '@/lib/admin/server'
import { ApiError } from '@/lib/api/errors'
import { cn } from '@/lib/utils'

import { Address } from './invitation-words'
import { MemberRowActions, ShowMoreMembers } from './member-actions'

/** The list: a table on a wide page, and a list where a table does not fit. */
export async function MemberList({
  pages,
  role,
  viewerId,
  locale,
  timezone
}: {
  pages: number
  role: Role | null
  viewerId: string | null
  locale: string
  timezone: string
}) {
  const t = await getTranslations('Admin.members')
  let found: Awaited<ReturnType<typeof getMembers>>
  let transfer: Transfer | null
  try {
    found = await getMembers(pages)
    const everybody = role === 'owner' && found.more ? await getEveryMember() : found.items
    transfer = toTransfer(everybody, { role, viewerId }, t('noEmail'))
  } catch (cause) {
    // The role was taken away since the page began: the same answer as without it.
    if (cause instanceof ApiError && cause.problem.status === 403) notFound()
    return (
      <ListMessage title={t('broken')} text={t('brokenText')}>
        {/* A plain anchor: it asks the server for the whole page again. */}
        <a href={`/${locale}${membersHref(pages)}`} className={accountButton('primary')}>
          {t('loadAgain')}
        </a>
      </ListMessage>
    )
  }

  const rows = found.items.map((item) => toMemberRow(item, { role, viewerId, locale, timezone }))
  if (!rows.length) {
    return (
      <ListMessage title={t('none')} text={t('noneText')}>
        <Link href="/app/admin/invitations" className={accountButton('quiet')}>
          {t('goInvitations')}
        </Link>
      </ListMessage>
    )
  }

  return (
    <>
      <MemberTable rows={rows} transfer={transfer} />
      <MemberCards rows={rows} transfer={transfer} />
      <ShowMoreMembers href={found.more ? membersHref(pages + 1) : null} shown={rows.length} />
    </>
  )
}

function ListMessage({
  title,
  text,
  children
}: {
  title: string
  text?: string
  children: ReactNode
}) {
  return (
    <div className="flex flex-col items-center gap-4 text-center">
      <div className="flex flex-col gap-1.5">
        <h2 className="text-account-lg font-semibold">{title}</h2>
        {text ? <p>{text}</p> : null}
      </div>
      {children}
    </div>
  )
}

export async function MembersLoading() {
  const t = await getTranslations('Admin.members')
  return (
    <div className="flex flex-col gap-4">
      <p role="status" className="sr-only">
        {t('loading')}
      </p>
      {['h-7.5 w-9/20', 'h-11', 'h-11', 'h-11'].map((size, index) => (
        <div key={index} aria-hidden="true" className={`rounded-md bg-muted ${size}`} />
      ))}
    </div>
  )
}

type Rows = { rows: MemberRow[]; transfer: Transfer | null }

const actionsOf = (row: MemberRow, transfer: Transfer | null) =>
  row.canManage ? <MemberRowActions row={row} transfer={row.self ? transfer : null} /> : null

const COLUMNS = [
  ['person', 'w-[24%]'],
  ['email', 'w-[24%]'],
  ['role', 'w-[16%]'],
  ['joined', 'w-[16%]'],
  ['actions', 'w-[20%]']
] as const
const CELL = 'border-b border-border py-3.5 pe-3 text-start align-top'

const Person = ({ row, you, noEmail }: { row: MemberRow; you: string; noEmail: string }) => (
  <>
    {row.name ? (
      <bdi>{row.name}</bdi>
    ) : row.email ? (
      <Address>{row.email}</Address>
    ) : (
      <span className="font-normal text-muted-foreground">{noEmail}</span>
    )}
    {row.self ? (
      <>
        {' '}
        <span className="font-normal whitespace-nowrap">{you}</span>
      </>
    ) : null}
  </>
)

const Email = ({ row, noEmail }: { row: MemberRow; noEmail: string }) =>
  row.email ? (
    <Address>{row.email}</Address>
  ) : (
    <span className="font-normal text-muted-foreground">{noEmail}</span>
  )

async function MemberTable({ rows, transfer }: Rows) {
  const t = await getTranslations('Admin.members')
  const role = await getTranslations('Account.roles')
  return (
    <table className="hidden w-full table-fixed border-separate border-spacing-0 text-account-sm xl:table">
      <thead>
        <tr>
          {COLUMNS.map(([name, width]) => (
            <th
              key={name}
              scope="col"
              className={cn(
                'border-b border-border pe-3 pb-2.5 text-start font-normal text-muted-foreground',
                width
              )}
            >
              {t(`columns.${name}`)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => (
          <tr key={row.id}>
            <th scope="row" data-row={index} tabIndex={-1} className={cn(CELL, 'outline-none')}>
              <Person row={row} you={t('you')} noEmail={t('noEmail')} />
            </th>
            <td className={CELL}>
              <Email row={row} noEmail={t('noEmail')} />
            </td>
            <td className={CELL}>{role(row.role)}</td>
            <td className={CELL}>{row.joined}</td>
            <td className={CELL}>
              <div className="-my-2.5">{actionsOf(row, transfer)}</div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

async function MemberCards({ rows, transfer }: Rows) {
  const t = await getTranslations('Admin.members')
  const role = await getTranslations('Account.roles')
  return (
    <ul className="rounded-account-group bg-muted text-account-sm xl:hidden">
      {rows.map((row, index) => {
        const actions = actionsOf(row, transfer)
        return (
          <li
            key={row.id}
            data-row={index}
            tabIndex={-1}
            className={cn(
              'group relative flex flex-col gap-0.5 px-4 pt-3.5 outline-none',
              actions ? 'pb-1' : 'pb-3.5'
            )}
          >
            <span
              aria-hidden="true"
              className="absolute start-4 end-0 top-0 h-px bg-background group-first:hidden"
            />
            <div className="flex justify-between gap-3 text-account-base">
              <span className="font-semibold">
                <Person row={row} you={t('you')} noEmail={t('noEmail')} />
              </span>
              <span>{role(row.role)}</span>
            </div>
            <p>
              <Email row={row} noEmail={t('noEmail')} />
            </p>
            <p className="text-muted-foreground">
              {t('columns.joined')}: {row.joined}
            </p>
            {actions}
          </li>
        )
      })}
    </ul>
  )
}
