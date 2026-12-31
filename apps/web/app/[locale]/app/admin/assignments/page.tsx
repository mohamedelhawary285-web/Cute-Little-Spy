import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { getTranslations, setRequestLocale } from 'next-intl/server'
import { Suspense } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { AreaMessage } from '@/components/account/area-parts'
import { AssignmentView } from '@/components/admin/assignment-lists'
import { AssignmentsBoard, AssignmentsNotice } from '@/components/admin/assignments-board'
import { AdminHead, AdminMain, PageLoading, PageMessage } from '@/components/admin/page-parts'
import { Link } from '@/i18n/navigation'
import { canChange, canRead } from '@/lib/admin/access'
import {
  assignmentsHref,
  readView,
  toCoverage,
  VIEWS,
  type Coverage,
  type View
} from '@/lib/admin/assignments'
import { readPages } from '@/lib/admin/invitations'
import { buildTree, type RegionRow } from '@/lib/admin/region-tree'
import { getAllRegions, getAssignments } from '@/lib/admin/server'
import { ApiError } from '@/lib/api/errors'
import { getAccess, getApi, getTenant } from '@/lib/records/server'
import { cn } from '@/lib/utils'
import { logCaught } from '@/lib/log'

// Per-person data: never a prerendered copy of somebody else's answer.
export const dynamic = 'force-dynamic'

export async function generateMetadata({
  params
}: PageProps<'/[locale]/app/admin/assignments'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Admin.assignments' })
  return { title: t('title') }
}

/**
 * Who covers which region (spec 002 T077; FR-036, FR-037, D77): by person, by
 * region, and what was withdrawn. The role is known before anything is sent,
 * so a person who may not read this page gets a real 404. There is no
 * `loading.tsx` for the same reason: it would answer 200 first.
 */
export default async function AssignmentsPage({
  params,
  searchParams
}: PageProps<'/[locale]/app/admin/assignments'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const access = await getAccess()
  // A role that could not be read is not a refusal.
  const known = access.usableTenant !== null
  if (known && !canRead(access.role, 'assignments')) notFound()

  const t = await getTranslations('Admin.assignments')
  const search = await searchParams
  const view = readView(search.view)
  const pages = readPages(search.pages)
  const [api, tenant] = await Promise.all([getApi(), getTenant()])
  // Without a usable team the page would have to guess whose these are.
  if (!known || !api?.tenantId) {
    return (
      <AreaMessage title={t('broken')} text={t('brokenText')}>
        <a href={`/${locale}${assignmentsHref(view, pages)}`} className={accountButton('primary')}>
          {t('loadAgain')}
        </a>
      </AreaMessage>
    )
  }

  return (
    <AdminMain>
      <Suspense
        fallback={
          <>
            <AdminHead title={t('title')} intro={t('intro')} />
            <PageLoading label={t('loading')} />
          </>
        }
      >
        <Assignments
          teamId={api.tenantId}
          mayChange={canChange(access.role, 'assignments')}
          view={view}
          pages={pages}
          locale={locale}
          timezone={tenant.timezone}
        />
      </Suspense>
    </AdminMain>
  )
}

async function Assignments({
  teamId,
  mayChange,
  view,
  pages,
  locale,
  timezone
}: {
  teamId: string
  mayChange: boolean
  view: View
  pages: number
  locale: string
  timezone: string
}) {
  const t = await getTranslations('Admin.assignments')
  const head = <AdminHead title={t('title')} intro={t('intro')} />
  let rows: RegionRow[]
  let coverage: Coverage
  try {
    const [regions, found] = await Promise.all([getAllRegions(), getAssignments()])
    rows = buildTree(regions, locale)
    coverage = toCoverage({ ...found, rows }, { locale, timezone })
  } catch (cause) {
    logCaught('admin.assignments', cause)
    // The role was taken away since the page began: the same answer as without it.
    if (cause instanceof ApiError && cause.problem.status === 403) notFound()
    return (
      <>
        {head}
        <PageMessage title={t('broken')} text={t('brokenText')}>
          {/* A plain anchor: it asks the server for the whole page again. */}
          <a
            href={`/${locale}${assignmentsHref(view, pages)}`}
            className={accountButton('primary')}
          >
            {t('loadAgain')}
          </a>
        </PageMessage>
      </>
    )
  }

  return (
    // Another team or view is another page: no message of the last one stays.
    <AssignmentsBoard
      key={`${teamId} ${view}`}
      team={{ id: teamId }}
      rows={rows}
      people={coverage.people}
    >
      <div>
        {head}
        <AssignmentsNotice />
      </div>
      <nav aria-label={t('show')} className="flex flex-wrap gap-2">
        {VIEWS.map((name) => (
          <Link
            key={name}
            href={assignmentsHref(name)}
            scroll={false}
            aria-current={name === view ? 'page' : undefined}
            className={cn(
              'flex min-h-11 items-center rounded-account-button px-4.5 text-account-sm focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-muted-foreground',
              name === view ? 'bg-primary font-semibold text-primary-foreground' : 'bg-muted'
            )}
          >
            {t(`views.${name}`)}
          </Link>
        ))}
      </nav>
      <AssignmentView
        view={view}
        pages={pages}
        coverage={coverage}
        hasRegions={rows.length > 0}
        canChange={mayChange}
      />
    </AssignmentsBoard>
  )
}
