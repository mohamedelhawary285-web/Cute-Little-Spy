import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { getTranslations, setRequestLocale } from 'next-intl/server'
import { Suspense } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { AreaMessage } from '@/components/account/area-parts'
import { ProblemAlert } from '@/components/account/problem-alert'
import { AuditFilterForm } from '@/components/admin/audit-filter'
import { AuditList } from '@/components/admin/audit-list'
import { AdminHead, AdminMain, PageLoading } from '@/components/admin/page-parts'
import { canRead } from '@/lib/admin/access'
import { auditHref, downloadHref, readFilter, timezoneName } from '@/lib/admin/audit-text'
import { readPages } from '@/lib/admin/invitations'
import { getAccess, getApi, getTenant } from '@/lib/records/server'

// Per-person data: never a prerendered copy of somebody else's answer.
export const dynamic = 'force-dynamic'

export async function generateMetadata({
  params
}: PageProps<'/[locale]/app/admin/audit'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Admin.audit' })
  return { title: t('title') }
}

/**
 * Who did what in this team, and when (spec 002 T094; US8, FR-043, FR-044).
 * The role is known before anything of the log is read, so a person who may
 * not read it gets a real 404. There is no `loading.tsx` for the same reason:
 * it would answer 200 first. Only the list streams.
 *
 * The filter and the download are drawn before anybody knows whether there is
 * something to filter. The list says so with a `data-audit` mark, and CSS then
 * hides what the design leaves out.
 */
export default async function AuditPage({
  params,
  searchParams
}: PageProps<'/[locale]/app/admin/audit'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const access = await getAccess()
  // A role that could not be read is not a refusal.
  const known = access.usableTenant !== null
  if (known && !canRead(access.role, 'audit')) notFound()

  const t = await getTranslations('Admin.audit')
  const search = await searchParams
  const filter = readFilter(search)
  const pages = readPages(search.pages)
  const [api, tenant] = await Promise.all([getApi(), getTenant()])
  // Without the team's timezone every day and time would be a guess.
  if (!known || !api?.tenantId || !tenant.name) {
    return (
      <AreaMessage title={t('broken')} text={t('brokenText')}>
        <a href={`/${locale}${auditHref(filter, pages)}`} className={accountButton('primary')}>
          {t('loadAgain')}
        </a>
      </AreaMessage>
    )
  }

  const { timezone } = tenant
  // Another team or filter is another list, and another form.
  const key = `${api.tenantId} ${auditHref(filter)}`
  const file = `/${locale}${downloadHref(filter)}`
  return (
    <AdminMain>
      <div className="group/audit contents">
        <AdminHead
          title={t('title')}
          intro={t('intro', { timezone: timezoneName(locale, timezone) })}
        >
          {/* A plain anchor: the answer is a file, or this page with a message. */}
          <a
            href={file}
            className={accountButton(
              'quiet',
              'hidden shrink-0 xl:group-has-[[data-audit=list]]/audit:inline-flex'
            )}
          >
            {t('download')}
          </a>
        </AdminHead>
        {search.download === 'failed' && !filter.problem ? (
          <div className="rounded-account-group bg-muted px-4 py-3.5">
            <ProblemAlert text={t('downloadFailed')} />
          </div>
        ) : null}
        <AuditFilterForm key={`form ${key}`} filter={filter} file={file} />
        {filter.problem ? null : (
          <Suspense key={`list ${key}`} fallback={<PageLoading label={t('loading')} />}>
            <AuditList filter={filter} pages={pages} locale={locale} timezone={timezone} />
          </Suspense>
        )}
      </div>
    </AdminMain>
  )
}
