import type { MarketSummary } from '@cute-little-spy/api-client'
import type { Metadata } from 'next'
import { getTranslations, setRequestLocale } from 'next-intl/server'
import { Suspense, type ReactNode } from 'react'

import { CompanyTable } from '@/components/records/company-table'
import { LatestChanges } from '@/components/records/latest-changes'
import { LoadFailed, PageMessage } from '@/components/records/page-message'
import { PriceHeadline } from '@/components/records/price-headline'
import { PriceStanding } from '@/components/records/price-standing'
import { WorkList } from '@/components/records/work-list'
import { buttonClass } from '@/components/ui/button'
import { redirect } from '@/i18n/navigation'
import { periodStarts } from '@/lib/analysis/periods'
import { ApiError } from '@/lib/api/errors'
import { formatMoment, formatMonth, todayIn } from '@/lib/records/format'
import { MOST_COMPARED, priceIndexOf, readMonth, type PriceIndex } from '@/lib/records/market'
import {
  getAccess,
  getApi,
  getCompanies,
  getComparison,
  getMarket,
  getTenant
} from '@/lib/records/server'
import { logCaught } from '@/lib/log'

const MAIN = 'flex flex-col gap-10 px-4 py-8 lg:gap-12 lg:px-12 lg:py-10'
const INDEX_WAIT_MS = 1000

export async function generateMetadata({ params }: PageProps<'/[locale]/app'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Dashboard' })
  return { title: t('title') }
}

/** What needs the price index, once it is there. */
async function Later({
  index,
  children
}: {
  index: Promise<PriceIndex | null>
  children: (found: PriceIndex | null) => ReactNode
}) {
  return children(await index)
}

/** Where we stand, what competitors did, and what waits for the reader (US14). */
export default async function DashboardPage({ params, searchParams }: PageProps<'/[locale]/app'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const t = await getTranslations({ locale, namespace: 'Dashboard' })
  const page = await getTranslations({ locale, namespace: 'Records.page' })
  const { period_start: asked } = await searchParams

  if (!(await getApi())) {
    return (
      <main className={MAIN}>
        <PageMessage level={1} title={page('signedOut')} text={page('signedOutText')} />
      </main>
    )
  }

  const [tenant, companies, access] = await Promise.all([getTenant(), getCompanies(), getAccess()])

  // A Field Supervisor's first page is "My area" (spec 002 T030; FR-002).
  if (access.isFieldSupervisor) redirect({ href: '/app/my-area', locale })
  const today = todayIn(tenant.timezone)
  const month = readMonth(asked, today)
  const rivals = companies.filter((c) => !c.isOwn)
  const compared = rivals.slice(0, MOST_COMPARED)

  // The first reader after a change waits for the index to be worked out, which
  // can take seconds. The figures do not wait for it longer than this.
  const standing: Promise<PriceIndex | null> = compared.length
    ? getComparison(
        month,
        compared.map((c) => c.id)
      ).then((found) => found && priceIndexOf(found, companies))
    : Promise.resolve(null)

  let market: MarketSummary
  let index: PriceIndex | null | undefined
  try {
    ;[market, index] = await Promise.all([
      getMarket(month),
      Promise.race([standing, new Promise<undefined>((done) => setTimeout(done, INDEX_WAIT_MS))])
    ])
    if (!market.companies.length) index = { state: 'missing', what: 'competitors' }
  } catch (cause) {
    logCaught('dashboard', cause)
    const forbidden = cause instanceof ApiError && cause.problem.status === 403
    return (
      <main className={MAIN}>
        <LoadFailed forbidden={forbidden} again={`/${locale}/app`} />
      </main>
    )
  }

  const monthName = (day: string) => formatMonth(locale, Date.parse(`${day}T00:00:00Z`))
  const months = periodStarts('month', new Date(`${today}T00:00:00Z`))
  if (!months.includes(month)) months.push(month)
  const moment = (at: string) => formatMoment(locale, at, tenant.timezone)
  const late = index === undefined
  const line = (found: PriceIndex | null | undefined) =>
    found?.state === 'ready' ? <PriceStanding standings={found.standings} /> : null
  const headline = {
    month,
    timezone: tenant.timezone,
    country: tenant.country,
    ownId: companies.find((c) => c.isOwn)?.id,
    canEdit: access.canEdit,
    compared: rivals.length > compared.length ? compared.length : null
  }

  return (
    <main className={MAIN}>
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div>
          {late ? (
            <Suspense fallback={<PriceHeadline index={{ state: 'computing' }} {...headline} />}>
              <Later index={standing}>
                {(found) => <PriceHeadline index={found} {...headline} />}
              </Later>
            </Suspense>
          ) : (
            <PriceHeadline index={index} {...headline} />
          )}
        </div>
        <form action={`/${locale}/app`} className="flex flex-wrap items-end gap-3 text-sm">
          <label className="flex flex-col gap-1 text-muted-foreground">
            {t('period')}
            <select
              name="period_start"
              defaultValue={month}
              className="min-h-11 w-44 rounded-md border border-input bg-card px-3 text-base text-foreground"
            >
              {months.map((m) => (
                <option key={m} value={m}>
                  {monthName(m)}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" className={buttonClass('outline')}>
            {t('show')}
          </button>
        </form>
      </div>

      {late ? (
        // Its room is kept, so what is below does not jump when it arrives.
        <Suspense fallback={<div aria-hidden="true" className="h-56" />}>
          <Later index={standing}>{line}</Later>
        </Suspense>
      ) : (
        line(index)
      )}

      {market.companies.length ? (
        <section aria-labelledby="competitors">
          <h2 id="competitors" className="text-lg font-semibold">
            {t('competitors')}
          </h2>
          <p className="mb-4 text-sm text-muted-foreground">
            {t('asOf', { time: moment(market.as_of) })}
          </p>
          <CompanyTable market={market} />
        </section>
      ) : null}

      <div className="grid gap-10 lg:grid-cols-2 lg:gap-16">
        <section aria-labelledby="changed">
          <h2 id="changed" className="mb-4 text-lg font-semibold">
            {t('changed')}
          </h2>
          <LatestChanges news={market.latest_changes} />
        </section>
        {market.work ? (
          <section aria-labelledby="work">
            <h2 id="work" className="text-lg font-semibold">
              {t('needsWork')}
            </h2>
            <p className="mb-4 text-sm text-muted-foreground">{t('needsWorkWho')}</p>
            <WorkList work={market.work} />
          </section>
        ) : null}
      </div>
    </main>
  )
}
