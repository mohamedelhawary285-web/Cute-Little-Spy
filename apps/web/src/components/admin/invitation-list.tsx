import { notFound } from 'next/navigation'
import { getTranslations } from 'next-intl/server'
import { Fragment, type ReactNode } from 'react'

import { LogoTile } from '@/components/account/account-logo'
import { accountButton } from '@/components/account/account-ui'
import { Logo } from '@/components/brand/logo'
import { Icon } from '@/components/ui/icon'
import { Link } from '@/i18n/navigation'
import type { Role } from '@/lib/admin/access'
import {
  invitationsHref,
  toRow,
  type InvitationRow,
  type InvitationStatus
} from '@/lib/admin/invitations'
import type { RegionRow } from '@/lib/admin/region-tree'
import { getInvitations } from '@/lib/admin/server'
import { ApiError } from '@/lib/api/errors'
import { cn } from '@/lib/utils'

import { InviteButton, RowActions, ShowOlder } from './invitation-controls'
import { Address } from './invitation-words'

/** The list: a table on a wide page, and a list where a table does not fit. */
export async function InvitationList({
  status,
  pages,
  role,
  regions,
  locale,
  timezone
}: {
  status: InvitationStatus | null
  pages: number
  role: Role | null
  /** Only for their names: null when they did not load. */
  regions: Promise<RegionRow[] | null>
  locale: string
  timezone: string
}) {
  const t = await getTranslations('Admin.invitations')
  let found: Awaited<ReturnType<typeof getInvitations>>
  try {
    found = await getInvitations(status, pages)
  } catch (cause) {
    // The role was taken away since the page began: the same answer as without it.
    if (cause instanceof ApiError && cause.problem.status === 403) notFound()
    return (
      <ListMessage title={t('broken')} text={t('brokenText')}>
        {/* A plain anchor: it asks the server for the whole page again. */}
        <a
          href={`/${locale}${invitationsHref(status, pages)}`}
          className={accountButton('primary')}
        >
          {t('loadAgain')}
        </a>
      </ListMessage>
    )
  }

  const names = new Map((await regions)?.map((region) => [region.id, region.name]))
  const rows = found.items.map((item) => toRow(item, { role, locale, timezone }, names))
  if (!rows.length) {
    return status ? (
      <ListMessage title={t(`noMatch.${status}`)}>
        <Link href={invitationsHref(null)} scroll={false} className={accountButton('quiet')}>
          {t('showAll')}
        </Link>
      </ListMessage>
    ) : (
      <ListMessage title={t('none')} text={t('noneText')} logo>
        <InviteButton />
      </ListMessage>
    )
  }

  return (
    <>
      <InvitationTable rows={rows} locale={locale} />
      <InvitationCards rows={rows} locale={locale} />
      <ShowOlder
        href={found.more ? invitationsHref(status, pages + 1) : null}
        shown={rows.length}
      />
    </>
  )
}

function ListMessage({
  title,
  text,
  logo,
  children
}: {
  title: string
  text?: string
  logo?: boolean
  children: ReactNode
}) {
  return (
    <div className="flex flex-col items-center gap-4 text-center">
      {logo ? (
        <LogoTile>
          <Logo name={null} look={[0.9, -0.6]} className="h-auto w-37.5" />
        </LogoTile>
      ) : null}
      <div className="flex flex-col gap-1.5">
        <h2 className="text-account-lg font-semibold">{title}</h2>
        {text ? <p>{text}</p> : null}
      </div>
      {children}
    </div>
  )
}

export async function ListLoading() {
  const t = await getTranslations('Admin.invitations')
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

const actionsOf = ({ id, email, planned, canResend, canRevoke }: InvitationRow) =>
  email && (canResend || canRevoke) ? (
    <RowActions target={{ id, email, planned }} canResend={canResend} canRevoke={canRevoke} />
  ) : null

const statusWeight = (status: InvitationStatus) => (status === 'pending' ? 'font-semibold' : '')

const COLUMNS = [
  ['email', 'w-[22%]'],
  ['role', 'w-[15%]'],
  ['status', 'w-[17%]'],
  ['sent', 'w-[16%]'],
  ['expires', 'w-[12%]'],
  ['actions', 'w-[18%]']
] as const
const CELL = 'border-b border-border py-3.5 pe-3 text-start align-top'

async function InvitationTable({ rows, locale }: { rows: InvitationRow[]; locale: string }) {
  const t = await getTranslations('Admin.invitations')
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
              <Email address={row.email} erased={t('erased')} />
            </th>
            <td className={CELL}>
              {role(row.role)}
              <PlannedNames names={row.regions} locale={locale} />
            </td>
            <td className={CELL}>
              <div className={statusWeight(row.status)}>{t(`status.${row.status}`)}</div>
              {row.notSent ? <NotSent text={t('notSent')} /> : null}
              {row.skipped ? (
                <div className="text-account-xs text-muted-foreground">
                  {t('skipped', { count: row.skipped })}
                </div>
              ) : null}
            </td>
            <td className={CELL}>
              {row.sent}
              {row.by ? (
                <div className="text-account-xs text-muted-foreground">
                  {t.rich('by', { person: () => <bdi>{row.by}</bdi> })}
                </div>
              ) : null}
            </td>
            <td className={CELL}>{row.expires}</td>
            <td className={CELL}>
              <div className="-my-2.5">{actionsOf(row)}</div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

async function InvitationCards({ rows, locale }: { rows: InvitationRow[]; locale: string }) {
  const t = await getTranslations('Admin.invitations')
  const role = await getTranslations('Account.roles')
  return (
    <ul className="rounded-account-group bg-muted text-account-sm xl:hidden">
      {rows.map((row, index) => {
        const actions = actionsOf(row)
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
                <Email address={row.email} erased={t('erased')} />
              </span>
              <span className={statusWeight(row.status)}>{t(`status.${row.status}`)}</span>
            </div>
            <div>
              {role(row.role)}
              <PlannedNames names={row.regions} locale={locale} />
            </div>
            {row.notSent ? <NotSent text={t('notSent')} /> : null}
            {row.skipped ? (
              <p className="text-muted-foreground">{t('skipped', { count: row.skipped })}</p>
            ) : null}
            <p className="text-muted-foreground">
              {row.by
                ? t.rich('sentBy', { date: row.sent, person: () => <bdi>{row.by}</bdi> })
                : t('sentOn', { date: row.sent })}
            </p>
            <p className="text-muted-foreground">{t('expiresOn', { date: row.expires })}</p>
            {actions}
          </li>
        )
      })}
    </ul>
  )
}

const Email = ({ address, erased }: { address: string | null; erased: string }) =>
  address ? (
    <Address>{address}</Address>
  ) : (
    <span className="font-normal text-muted-foreground">{erased}</span>
  )

const PlannedNames = ({ names, locale }: { names: string[]; locale: string }) =>
  names.length ? (
    <div className="text-account-xs text-muted-foreground">
      {names.map((name, index) => (
        <Fragment key={index}>
          {index ? (locale === 'ar' ? '، ' : ', ') : null}
          <bdi>{name}</bdi>
        </Fragment>
      ))}
    </div>
  ) : null

/** An icon and bold words, never colour alone (T012). */
const NotSent = ({ text }: { text: string }) => (
  <div className="flex items-center gap-1.5 font-semibold">
    <Icon name="alert" className="size-4.5" />
    {text}
  </div>
)
