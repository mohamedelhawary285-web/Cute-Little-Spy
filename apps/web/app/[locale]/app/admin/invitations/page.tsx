import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { getTranslations, setRequestLocale } from 'next-intl/server'
import { Suspense } from 'react'

import { ACCOUNT_TYPE, accountButton, AccountTitle } from '@/components/account/account-ui'
import { AreaMessage } from '@/components/account/area-parts'
import { BoardNotice, FilterSelect, InviteButton } from '@/components/admin/invitation-controls'
import { InvitationList } from '@/components/admin/invitation-list'
import { InvitationsBoard } from '@/components/admin/invitations-board'
import { PageLoading } from '@/components/admin/page-parts'
import { Link } from '@/i18n/navigation'
import { canRead, rolesToInvite } from '@/lib/admin/access'
import { invitationsHref, readPages, readStatus, STATUSES } from '@/lib/admin/invitations'
import { buildTree } from '@/lib/admin/region-tree'
import { getAllRegions } from '@/lib/admin/server'
import { getAccess, getApi, getTenant } from '@/lib/records/server'
import { cn } from '@/lib/utils'

// Per-person data: never a prerendered copy of somebody else's answer.
export const dynamic = 'force-dynamic'

export async function generateMetadata({
  params
}: PageProps<'/[locale]/app/admin/invitations'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Admin.invitations' })
  return { title: t('title') }
}

/**
 * Everyone invited to the team (spec 002 T047; FR-014 to FR-022, FR-042). The
 * role is known before anything is sent, so a person who may not read this page
 * gets a real 404 and no address. There is no `loading.tsx` for the same
 * reason: it would answer 200 first. Only the list streams.
 */
export default async function InvitationsPage({
  params,
  searchParams
}: PageProps<'/[locale]/app/admin/invitations'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const access = await getAccess()
  // A role that could not be read is not a refusal.
  const known = access.usableTenant !== null
  if (known && !canRead(access.role, 'invitations')) notFound()

  const t = await getTranslations('Admin.invitations')
  const search = await searchParams
  const status = readStatus(search.status)
  const pages = readPages(search.pages)
  const [api, tenant] = await Promise.all([getApi(), getTenant()])
  // Without the team's name, language and timezone the page would have to guess.
  if (!known || !api?.tenantId || !tenant.name) {
    return (
      <AreaMessage title={t('broken')} text={t('brokenText')}>
        <a
          href={`/${locale}${invitationsHref(status, pages)}`}
          className={accountButton('primary')}
        >
          {t('loadAgain')}
        </a>
      </AreaMessage>
    )
  }

  const { name, timezone, defaultLocale } = tenant
  // Not waited for here. Without them the invitations still work.
  const regions = getAllRegions().then(
    (all) => buildTree(all, locale),
    () => null
  )
  return (
    <main
      className={cn(
        'flex min-w-0 flex-col gap-5 px-4 pt-4 pb-6 lg:gap-7 lg:px-10 lg:pt-12 lg:pb-8',
        ACCOUNT_TYPE
      )}
    >
      {/* Another team is another page: no open form or message of the last one stays. */}
      <InvitationsBoard
        key={api.tenantId}
        team={{ id: api.tenantId, name, timezone, defaultLocale }}
        roles={rolesToInvite(access.role)}
        regions={regions}
      >
        <div>
          <div className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between md:gap-8">
            <div className="flex max-w-160 flex-col gap-1.5">
              <AccountTitle size="area">{t('title')}</AccountTitle>
              <p className="text-pretty text-muted-foreground">
                {t.rich('intro', { team: () => <bdi>{name}</bdi> })}
              </p>
            </div>
            <InviteButton className="shrink-0" />
          </div>
          <BoardNotice />
        </div>
        <nav aria-label={t('show')} className="hidden flex-wrap gap-2 md:flex">
          {[null, ...STATUSES].map((filter) => (
            <Link
              key={filter ?? 'all'}
              href={invitationsHref(filter)}
              scroll={false}
              aria-current={filter === status ? 'true' : undefined}
              className={cn(
                'flex min-h-11 items-center rounded-account-button px-4.5 text-account-sm focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-muted-foreground',
                filter === status ? 'bg-primary font-semibold text-primary-foreground' : 'bg-muted'
              )}
            >
              {filter ? t(`status.${filter}`) : t('all')}
            </Link>
          ))}
        </nav>
        <FilterSelect status={status} />
        <Suspense key={status ?? 'all'} fallback={<PageLoading label={t('loading')} />}>
          <InvitationList
            status={status}
            pages={pages}
            role={access.role}
            regions={regions}
            locale={locale}
            timezone={timezone}
          />
        </Suspense>
      </InvitationsBoard>
    </main>
  )
}
