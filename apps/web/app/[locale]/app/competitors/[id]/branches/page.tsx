import type { BranchList, StoreImage } from '@cute-little-spy/api-client'
import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { getTranslations, setRequestLocale } from 'next-intl/server'

import { BranchForm } from '@/components/records/branch-form'
import { BranchesMap } from '@/components/records/branches-map'
import { DistanceLine } from '@/components/records/distance-line'
import { LoadFailed, PageMessage } from '@/components/records/page-message'
import { PictureGallery } from '@/components/records/picture-gallery'
import { PictureUpload } from '@/components/records/picture-upload'
import { StateTag } from '@/components/records/price-text'
import { RemoveForm } from '@/components/records/remove-form'
import { Link } from '@/i18n/navigation'
import { ApiError } from '@/lib/api/errors'
import { mapTilesUrl } from '@/lib/public-addresses'
import { formatDay, formatDistance, todayIn } from '@/lib/records/format'
import {
  getAccess,
  getApi,
  getBranchRegions,
  getCompany,
  getPictures,
  getRegions,
  getTenant
} from '@/lib/records/server'
import { companyHref, UUID } from '@/lib/records/types'
import { cn } from '@/lib/utils'
import { logCaught } from '@/lib/log'

/** A record someone is reviewing cannot be changed (spec 005). */
const OPEN = ['approved', 'draft', 'correction_requested']

export async function generateMetadata({
  params
}: PageProps<'/[locale]/app/competitors/[id]/branches'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Shell' })
  return { title: t('tabs.branches') }
}

/** Where a company's branches are, among ours, and what they look like (US13). */
export default async function BranchesPage({
  params,
  searchParams
}: PageProps<'/[locale]/app/competitors/[id]/branches'>) {
  const { locale, id } = await params
  setRequestLocale(locale)
  const t = await getTranslations({ locale, namespace: 'Records' })
  const { branch: asked } = await searchParams
  const href = companyHref(id, 'branches')

  const api = await getApi()
  if (!api) {
    return (
      <main className="px-4 py-8 lg:px-12 lg:py-10">
        <PageMessage level={1} title={t('page.signedOut')} text={t('page.signedOutText')} />
      </main>
    )
  }

  let company
  let list: BranchList
  let pictures: StoreImage[] = []
  let chosen
  try {
    company = await getCompany(id)
    if (company && UUID.test(id)) {
      list = await api.client.call('list_branches_branches_get', { query: { company_id: id } })
      chosen = list.items.find((b) => b.id === asked) ?? list.items[0]
      if (chosen) pictures = await getPictures({ location_id: chosen.id })
    }
  } catch (cause) {
    logCaught('branches', cause)
    const forbidden = cause instanceof ApiError && cause.problem.status === 403
    return (
      <main className="px-4 py-8 lg:px-12 lg:py-10">
        <LoadFailed forbidden={forbidden} again={`/${locale}${href}`} />
      </main>
    )
  }
  if (!company) notFound()

  const { items, own, unplaced } = list!
  const access = await getAccess()
  const [tenant, regions, regionOf] = await Promise.all([
    getTenant(),
    access.canEdit ? getRegions(locale) : null,
    access.canEdit ? getBranchRegions(id) : ({} as Record<string, string>)
  ])
  const today = todayIn(tenant.timezone)
  const tiles = mapTilesUrl()
  const numbered = items.map((b, i) => ({ ...b, number: i + 1 }))
  const placed = numbered.flatMap((b) =>
    b.lat === null || b.lng === null
      ? []
      : [
          {
            id: b.id,
            number: b.number,
            name: b.name,
            lat: b.lat,
            lng: b.lng,
            nearestId: b.nearest?.branch_id ?? null
          }
        ]
  )
  const distances = numbered.flatMap((b) =>
    b.nearest ? [{ number: b.number, metres: b.nearest.metres }] : []
  )
  const closest = distances.length ? Math.min(...distances.map((d) => d.metres)) : null
  const approved = items.filter((b) => b.review_state === 'approved').length
  const missing = numbered.filter((b) => b.lat === null)
  const kilometres = (metres: number) => formatDistance(locale, metres)
  const pictureCount = (b: { pictures: number; latest_picture_on: string | null }) => (
    <>
      {t('branches.pictures', { count: b.pictures })}
      {b.latest_picture_on
        ? `${locale === 'ar' ? '،' : ','} ${t('branches.latest', { day: formatDay(locale, b.latest_picture_on) })}`
        : null}
    </>
  )
  // Without the regions a branch cannot be saved, so no form is offered.
  const form = (branch?: (typeof items)[number]) =>
    access.canEdit && regions && (!branch || OPEN.includes(branch.review_state)) ? (
      <BranchForm
        key={branch?.id ?? 'new'}
        company={company}
        regions={regions}
        canAddRegion={access.canRemoveApproved}
        today={today}
        around={{ branches: placed, own, tiles }}
        branch={
          branch && {
            id: branch.id,
            name: branch.name,
            address: branch.address,
            regionId: regionOf[branch.id] ?? null,
            lat: branch.lat,
            lng: branch.lng,
            approved: branch.review_state === 'approved'
          }
        }
      />
    ) : null

  if (!items.length) {
    return (
      <main className="flex flex-col gap-8 px-4 py-8 lg:px-12 lg:py-10">
        <h1 className="text-xl font-semibold">
          {t.rich('branches.title', {
            company: company.name,
            count: 0,
            name: (c) => <bdi>{c}</bdi>
          })}
        </h1>
        <PageMessage
          logo
          title={t('branches.empty')}
          text={access.canEdit ? t('branches.emptyEditor') : t('branches.emptyReader')}
        >
          {form()}
        </PageMessage>
      </main>
    )
  }

  const shown = chosen!
  const shownApproved = shown.review_state === 'approved'
  return (
    <main className="flex flex-col gap-8 px-4 py-8 lg:gap-10 lg:px-12 lg:py-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">
            {t.rich('branches.title', {
              company: company.name,
              count: approved,
              name: (c) => <bdi>{c}</bdi>
            })}
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            {closest !== null
              ? t('branches.closest', { distance: kilometres(closest) })
              : !company.isOwn && !own.length
                ? t('branches.noOwn')
                : null}{' '}
            {items.length > approved
              ? t('branches.waiting', { count: items.length - approved })
              : null}
          </p>
        </div>
        {form()}
      </div>

      <DistanceLine branches={distances} />

      <div className="grid gap-8 lg:grid-cols-5">
        <div className="flex min-w-0 flex-col gap-3 lg:col-span-3">
          <BranchesMap
            href={href}
            className="h-64 lg:h-108"
            branches={placed}
            own={own}
            tiles={tiles}
            isOwn={company.isOwn}
            chosenId={shown.id}
          />
          <ul className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
            <li className="flex items-center gap-2">
              <span
                aria-hidden="true"
                className={cn(
                  'size-4 rounded-full border-2 border-foreground',
                  company.isOwn && 'bg-foreground'
                )}
              />
              <bdi>{company.name}</bdi>
            </li>
            {company.isOwn ? null : (
              <li className="flex items-center gap-2">
                <span aria-hidden="true" className="mx-0.5 size-3 rotate-45 bg-foreground" />
                {t('branches.ours')}
              </li>
            )}
          </ul>
          {unplaced > 0 ? (
            <p className="text-sm text-muted-foreground">
              {t('branches.unplaced', { count: unplaced, name: missing[0]?.name ?? '' })}
            </p>
          ) : null}
        </div>

        <ol
          aria-label={t('branches.list')}
          className="max-h-120 min-w-0 divide-y divide-border self-start overflow-y-auto border-y border-border lg:col-span-2"
        >
          {numbered.map((b) => {
            const current = b.id === shown.id
            return (
              <li
                key={b.id}
                className={cn('flex flex-wrap items-center gap-3 pe-4', current && 'bg-muted')}
              >
                <Link
                  href={{ pathname: href, query: { branch: b.id } }}
                  scroll={false}
                  aria-current={current ? 'true' : undefined}
                  className="flex min-w-0 flex-1 items-center gap-4 py-3.5 ps-4 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-foreground"
                >
                  <span
                    className={cn(
                      'flex size-8 shrink-0 items-center justify-center rounded-full border-2 border-foreground text-sm',
                      b.lat === null && 'border-dashed',
                      company.isOwn && b.lat !== null && 'bg-foreground text-background'
                    )}
                  >
                    {b.number}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold break-words">
                      <bdi>{b.name}</bdi>
                    </span>
                    <span className="block text-sm">{pictureCount(b)}</span>
                    {b.review_state !== 'approved' ? (
                      <span className="mt-1 block">
                        <StateTag state={b.review_state} />
                      </span>
                    ) : null}
                  </span>
                  {b.nearest ? (
                    <bdi className="font-semibold whitespace-nowrap">
                      {kilometres(b.nearest.metres)}
                    </bdi>
                  ) : null}
                </Link>
                {b.lat === null
                  ? (form(b) ?? <span className="text-sm">{t('branches.noLocation')}</span>)
                  : null}
              </li>
            )
          })}
        </ol>
      </div>

      <section aria-labelledby="inside" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 id="inside" className="text-lg font-semibold">
              {t.rich('branches.inside', { branch: shown.name, name: (c) => <bdi>{c}</bdi> })}
            </h2>
            <p className="text-sm text-muted-foreground">
              {shown.address ? (
                <span className="block">
                  <bdi>{shown.address}</bdi>
                </span>
              ) : null}
              <span>{pictureCount(shown)}</span>
            </p>
          </div>
          {access.canEdit ? (
            <div className="flex flex-wrap items-center gap-3">
              {shown.lat === null ? null : form(shown)}
              {shownApproved ? (
                access.canRemoveApproved ? (
                  <RemoveForm
                    kind="branch"
                    id={shown.id}
                    what={shown.name}
                    approved
                    companyId={company.id}
                  />
                ) : null
              ) : OPEN.includes(shown.review_state) ? (
                <RemoveForm
                  kind="branch"
                  id={shown.id}
                  what={shown.name}
                  approved={false}
                  companyId={company.id}
                />
              ) : null}
              <PictureUpload
                key={`pictures-${shown.id}`}
                subject={{ location_id: shown.id }}
                name={shown.name}
                today={today}
              />
            </div>
          ) : null}
        </div>
        {pictures.length ? (
          <PictureGallery pictures={pictures} access={access} today={today} />
        ) : (
          <p className="text-sm">
            {t(access.canEdit ? 'pictures.noneEditor' : 'pictures.noneReader')}
          </p>
        )}
      </section>
    </main>
  )
}
