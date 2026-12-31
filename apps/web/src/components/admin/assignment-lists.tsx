import { getTranslations } from 'next-intl/server'

import { accountButton } from '@/components/account/account-ui'
import { ProblemAlert } from '@/components/account/problem-alert'
import { Link } from '@/i18n/navigation'
import {
  assignmentsHref,
  PER_PAGE,
  type Coverage,
  type Held,
  type Person,
  type View,
  type Withdrawn
} from '@/lib/admin/assignments'
import { cn } from '@/lib/utils'

import { AssignButton, WithdrawButton } from './assignments-board'
import { Address } from './invitation-words'
import { ShowMoreMembers } from './member-actions'
import { PageMessage } from './page-parts'

/** What one view of the assignments page shows (spec 002 T077; FR-036, D77). */
export async function AssignmentView({
  view,
  pages,
  coverage,
  hasRegions,
  canChange
}: {
  view: View
  pages: number
  coverage: Coverage
  hasRegions: boolean
  canChange: boolean
}) {
  const t = await getTranslations('Admin.assignments')
  const all = coverage[view]
  const shown = Math.min(all.length, pages * PER_PAGE)
  const more = (
    <ShowMoreMembers
      href={all.length > shown ? assignmentsHref(view, pages + 1) : null}
      shown={shown}
      label={view === 'people' ? t('more') : t('moreRows')}
    />
  )

  if (view === 'withdrawn') {
    if (!all.length) return <PageMessage title={t('noneWithdrawn')} />
    const rows = coverage.withdrawn.slice(0, shown)
    return (
      <>
        <WithdrawnTable rows={rows} />
        <WithdrawnCards rows={rows} />
        {more}
      </>
    )
  }
  if (view === 'people' && !all.length) {
    return (
      <PageMessage title={t('noPeople')} text={canChange ? t('noPeopleText') : undefined}>
        {canChange ? (
          <Link href="/app/admin/invitations" className={accountButton('primary')}>
            {t('invite')}
          </Link>
        ) : null}
      </PageMessage>
    )
  }
  if (!hasRegions) {
    return (
      <PageMessage title={t('noRegions')} text={canChange ? t('noRegionsText') : undefined}>
        {canChange ? (
          <Link href="/app/admin/regions" className={accountButton('primary')}>
            {t('goRegions')}
          </Link>
        ) : null}
      </PageMessage>
    )
  }
  if (view === 'people') {
    return (
      <div className="flex max-w-205 flex-col gap-4">
        {coverage.people.slice(0, shown).map((person, index) => (
          <PersonCard key={person.id} person={person} index={index} canChange={canChange} />
        ))}
        {more}
      </div>
    )
  }
  if (!all.length) return <PageMessage title={t('noneAssigned')} />
  return (
    <div className="flex max-w-205 flex-col gap-4">
      <p className="text-muted-foreground">{t('several')}</p>
      {coverage.regions.slice(0, shown).map(({ region, held }, index) => (
        <section key={region.id} data-row={index} tabIndex={-1} className={CARD}>
          <h2 className="flex flex-wrap items-baseline gap-x-2.5 font-semibold">
            <bdi>{region.name}</bdi>
            <bdi className="text-account-sm font-normal text-muted-foreground">{region.other}</bdi>
          </h2>
          <HeldList held={held} by="person" canChange={canChange} />
        </section>
      ))}
      {coverage.allCovered ? (
        <p className="text-account-sm text-muted-foreground">{t('allCovered')}</p>
      ) : null}
      {more}
    </div>
  )
}

const CARD = 'flex flex-col gap-2.5 rounded-account-group bg-muted p-4 outline-none lg:px-6'

async function PersonCard({
  person,
  index,
  canChange
}: {
  person: Person
  index: number
  canChange: boolean
}) {
  const t = await getTranslations('Admin.assignments')
  const members = await getTranslations('Admin.members')
  return (
    <section data-row={index} tabIndex={-1} className={CARD}>
      <div className="flex flex-wrap items-center justify-between gap-x-4">
        <div className="min-w-0">
          <h2 className="font-semibold">
            {person.name ? (
              <bdi>{person.name}</bdi>
            ) : person.email ? (
              <Address>{person.email}</Address>
            ) : (
              members('noEmail')
            )}
          </h2>
          {person.name && person.email ? (
            <p className="text-account-sm text-muted-foreground">
              <Address>{person.email}</Address>
            </p>
          ) : null}
        </div>
        {canChange ? <AssignButton person={person} /> : null}
      </div>
      {person.held.length ? (
        <HeldList held={person.held} by="region" canChange={canChange} />
      ) : (
        <ProblemAlert quiet text={t('nothing')} />
      )}
    </section>
  )
}

async function HeldList({
  held,
  by,
  canChange
}: {
  held: Held[]
  by: 'region' | 'person'
  canChange: boolean
}) {
  const t = await getTranslations('Admin.assignments')
  const members = await getTranslations('Admin.members')
  return (
    <ul>
      {held.map((one) => (
        <li
          key={one.id}
          className="flex min-h-13 flex-wrap items-center justify-between gap-x-4 border-t border-background"
        >
          <span className="flex min-w-0 flex-col items-start py-2">
            <bdi className="wrap-anywhere">
              {by === 'region' ? one.region : (one.person ?? members('noEmail'))}
            </bdi>
            <span className="text-account-sm text-muted-foreground">
              {t('canSince', { can: one.canSubmit ? t('submit') : t('view'), date: one.since })}
            </span>
          </span>
          {canChange ? <WithdrawButton held={one} /> : null}
        </li>
      ))}
    </ul>
  )
}

const COLUMNS = [
  ['person', 'w-[26%]'],
  ['region', 'w-[24%]'],
  ['could', 'w-[18%]'],
  ['from', 'w-[16%]'],
  ['until', 'w-[16%]']
] as const
const CELL = 'border-b border-border py-3.5 pe-3 text-start align-top'

async function getNames() {
  const t = await getTranslations('Admin.assignments')
  const members = await getTranslations('Admin.members')
  const nameOf = (row: Withdrawn) =>
    row.former ? t('former') : <bdi>{row.person ?? members('noEmail')}</bdi>
  return { t, nameOf }
}

async function WithdrawnTable({ rows }: { rows: Withdrawn[] }) {
  const { t, nameOf } = await getNames()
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
              {nameOf(row)}
            </th>
            <td className={CELL}>
              <bdi>{row.region}</bdi>
            </td>
            <td className={CELL}>{row.canSubmit ? t('submit') : t('view')}</td>
            <td className={CELL}>{row.since}</td>
            <td className={CELL}>{row.until}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

async function WithdrawnCards({ rows }: { rows: Withdrawn[] }) {
  const { t, nameOf } = await getNames()
  return (
    <ul className="divide-y divide-background rounded-account-group bg-muted px-4 xl:hidden">
      {rows.map((row, index) => (
        <li
          key={row.id}
          data-row={index}
          tabIndex={-1}
          className="flex flex-col items-start py-3.5 outline-none"
        >
          <span className="font-semibold">{nameOf(row)}</span>
          <bdi>{row.region}</bdi>
          <span className="text-account-sm text-muted-foreground">
            {row.canSubmit ? t('submit') : t('view')}
          </span>
          <span className="text-account-sm text-muted-foreground">
            {t('fromUntil', { from: row.since, until: row.until })}
          </span>
        </li>
      ))}
    </ul>
  )
}
