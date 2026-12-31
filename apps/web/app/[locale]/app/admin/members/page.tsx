import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { getTranslations, setRequestLocale } from 'next-intl/server'
import { Suspense } from 'react'

import { ACCOUNT_TYPE, accountButton, AccountTitle } from '@/components/account/account-ui'
import { AreaMessage } from '@/components/account/area-parts'
import { MemberList } from '@/components/admin/member-list'
import { MembersNotice } from '@/components/admin/member-actions'
import { MembersBoard } from '@/components/admin/members-board'
import { PageLoading } from '@/components/admin/page-parts'
import { canRead } from '@/lib/admin/access'
import { readPages } from '@/lib/admin/invitations'
import { membersHref } from '@/lib/admin/members'
import { getAccess, getApi, getTenant } from '@/lib/records/server'
import { cn } from '@/lib/utils'

// Per-person data: never a prerendered copy of somebody else's answer.
export const dynamic = 'force-dynamic'

export async function generateMetadata({
  params
}: PageProps<'/[locale]/app/admin/members'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Admin.members' })
  return { title: t('title') }
}

/**
 * The team's members (spec 002 T072; US4, FR-032, FR-033). The role is known
 * before anything member-shaped is read, so a person who may not read this
 * page gets a real 404 and no member. There is no `loading.tsx` for the same
 * reason: it would answer 200 first. Only the list streams.
 */
export default async function MembersPage({
  params,
  searchParams
}: PageProps<'/[locale]/app/admin/members'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const access = await getAccess()
  // A role that could not be read is not a refusal.
  const known = access.usableTenant !== null
  if (known && !canRead(access.role, 'members')) notFound()

  const t = await getTranslations('Admin.members')
  const search = await searchParams
  const pages = readPages(search.pages)
  const [api, tenant] = await Promise.all([getApi(), getTenant()])
  // Without a usable team the page would have to guess whose members these are.
  if (!known || !api?.tenantId) {
    return (
      <AreaMessage title={t('broken')} text={t('brokenText')}>
        <a href={`/${locale}${membersHref(pages)}`} className={accountButton('primary')}>
          {t('loadAgain')}
        </a>
      </AreaMessage>
    )
  }

  const { timezone } = tenant
  return (
    <main
      className={cn(
        'flex min-w-0 flex-col gap-5 px-4 pt-4 pb-6 lg:gap-7 lg:px-10 lg:pt-12 lg:pb-8',
        ACCOUNT_TYPE
      )}
    >
      {/* Another team is another page: no open form or message of the last one stays. */}
      <MembersBoard key={api.tenantId} team={{ id: api.tenantId, name: tenant.name }}>
        <div>
          <div className="flex max-w-160 flex-col gap-1.5">
            <AccountTitle size="area">{t('title')}</AccountTitle>
            <p className="text-pretty text-muted-foreground">{t('intro')}</p>
          </div>
          <MembersNotice />
        </div>
        <Suspense key={pages} fallback={<PageLoading label={t('loading')} />}>
          <MemberList
            pages={pages}
            role={access.role}
            viewerId={access.userId}
            locale={locale}
            timezone={timezone}
          />
        </Suspense>
      </MembersBoard>
    </main>
  )
}
