import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { getTranslations, setRequestLocale } from 'next-intl/server'
import { Suspense } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { AreaMessage } from '@/components/account/area-parts'
import { AdminHead, AdminMain, PageLoading, PageMessage } from '@/components/admin/page-parts'
import { RegionTree } from '@/components/admin/region-tree'
import { AddRegionButton, RegionsBoard, RegionsNotice } from '@/components/admin/regions-board'
import { canChange, canRead } from '@/lib/admin/access'
import { buildTree, type RegionRow } from '@/lib/admin/region-tree'
import { getAllRegions } from '@/lib/admin/server'
import { ApiError } from '@/lib/api/errors'
import { getAccess, getApi, getTenant } from '@/lib/records/server'
import { logCaught } from '@/lib/log'

// Per-person data: never a prerendered copy of somebody else's answer.
export const dynamic = 'force-dynamic'

const HREF = '/app/admin/regions'

export async function generateMetadata({
  params
}: PageProps<'/[locale]/app/admin/regions'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Admin.regions' })
  return { title: t('title') }
}

/**
 * The team's regions (spec 002 T076; FR-035). The role is known before
 * anything is sent, so a person who may not read this page gets a real 404.
 * There is no `loading.tsx` for the same reason: it would answer 200 first.
 */
export default async function RegionsPage({ params }: PageProps<'/[locale]/app/admin/regions'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const access = await getAccess()
  // A role that could not be read is not a refusal.
  const known = access.usableTenant !== null
  if (known && !canRead(access.role, 'regions')) notFound()

  const t = await getTranslations('Admin.regions')
  const [api, tenant] = await Promise.all([getApi(), getTenant()])
  // Without a usable team the page would have to guess whose regions these are.
  if (!known || !api?.tenantId) {
    return (
      <AreaMessage title={t('broken')} text={t('brokenText')}>
        <a href={`/${locale}${HREF}`} className={accountButton('primary')}>
          {t('loadAgain')}
        </a>
      </AreaMessage>
    )
  }

  const head = <AdminHead title={t('title')} intro={t('intro')} />
  return (
    <AdminMain>
      <Suspense
        fallback={
          <>
            {head}
            <PageLoading label={t('loading')} />
          </>
        }
      >
        <Regions
          team={{ id: api.tenantId, country: tenant.country }}
          mayChange={canChange(access.role, 'regions')}
          locale={locale}
        />
      </Suspense>
    </AdminMain>
  )
}

async function Regions({
  team,
  mayChange,
  locale
}: {
  team: { id: string; country: string }
  mayChange: boolean
  locale: string
}) {
  const t = await getTranslations('Admin.regions')
  const words = { title: t('title'), intro: t('intro') }
  let rows: RegionRow[]
  try {
    rows = buildTree(await getAllRegions(), locale)
  } catch (cause) {
    logCaught('admin.regions', cause)
    // The role was taken away since the page began: the same answer as without it.
    if (cause instanceof ApiError && cause.problem.status === 403) notFound()
    return (
      <>
        <AdminHead {...words} />
        <PageMessage title={t('broken')} text={t('brokenText')}>
          {/* A plain anchor: it asks the server for the whole page again. */}
          <a href={`/${locale}${HREF}`} className={accountButton('primary')}>
            {t('loadAgain')}
          </a>
        </PageMessage>
      </>
    )
  }

  return (
    // Another team is another page: no open form or message of the last one stays.
    <RegionsBoard key={team.id} team={team} rows={rows}>
      <div>
        <AdminHead {...words}>
          {mayChange && rows.length ? <AddRegionButton className="shrink-0" /> : null}
        </AdminHead>
        <RegionsNotice />
      </div>
      {rows.length ? (
        <RegionTree canChange={mayChange} />
      ) : (
        <PageMessage title={t('none')} text={mayChange ? t('noneText') : t('noneRead')} logo>
          {mayChange ? <AddRegionButton /> : null}
        </PageMessage>
      )}
    </RegionsBoard>
  )
}
